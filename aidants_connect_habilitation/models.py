from datetime import timedelta
from functools import cached_property
from typing import TYPE_CHECKING, Optional
from uuid import uuid4

from django.conf import settings
from django.core.mail import send_mail
from django.db import models, transaction
from django.db.models import SET_NULL, Q
from django.db.utils import IntegrityError
from django.dispatch import Signal
from django.http import HttpRequest
from django.urls import reverse
from django.utils.crypto import get_random_string
from django.utils.timezone import now

from phonenumber_field.modelfields import PhoneNumberField

from aidants_connect_common.constants import (
    EMAIL_FORMAT_ERROR_MESSAGE,
    MessageStakeholders,
    RequestOriginConstants,
    RequestStatusConstants,
)
from aidants_connect_common.utils import (
    build_url,
    generate_new_datapass_id,
    render_email,
)
from aidants_connect_web.constants import ReferentRequestStatuses

if TYPE_CHECKING:
    from aidants_connect_web.models import Organisation

__all__ = [
    "PersonWithResponsibilities",
    "Issuer",
    "IssuerEmailConfirmation",
    "Manager",
    "OrganisationRequest",
    "AidantRequest",
    "RequestMessage",
    "email_confirmation_sent",
]


def _new_uuid():
    return uuid4()


class PersonEmailField(models.EmailField):
    def __init__(self, **kwargs):
        kwargs["max_length"] = 150
        kwargs["verbose_name"] = "Adresse e-mail"
        kwargs["help_text"] = "Format attendu : prenom-nom@exemple.fr"
        super().__init__(**kwargs)

    def formfield(self, **kwargs):
        return super().formfield(
            **{
                "error_messages": {
                    "invalid": EMAIL_FORMAT_ERROR_MESSAGE,
                    "required": EMAIL_FORMAT_ERROR_MESSAGE,
                },
                **kwargs,
            }
        )


class Person(models.Model):
    first_name = models.CharField("Prénom", max_length=150)
    last_name = models.CharField("Nom", max_length=150)
    email = PersonEmailField()
    profession = models.CharField("Profession", blank=False, max_length=150)

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    def save(
        self, *, force_insert=False, force_update=False, using=None, update_fields=None
    ):
        if self.email:
            self.email = self.email.lower()
        if update_fields is not None:
            update_fields = {"email"}.union(update_fields)
        super().save(
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )

    def get_full_name(self):
        return str(self)

    class Meta:
        abstract = True


class PersonWithResponsibilities(Person):
    phone = PhoneNumberField("Téléphone", blank=True)

    class Meta:
        abstract = True


class Issuer(PersonWithResponsibilities):
    email = PersonEmailField(unique=True)
    issuer_id = models.UUIDField(
        "Identifiant de demandeur", default=_new_uuid, unique=True
    )

    email_verified = models.BooleanField(verbose_name="Email vérifié", default=False)

    def get_absolute_url(self):
        return reverse(
            "habilitation_issuer_page",
            kwargs={"issuer_id": self.issuer_id},
        )

    class Meta:
        verbose_name = "Demandeur"


class EmailConfirmationManager(models.Manager):
    def all_expired(self):
        return self.filter(self.expired_q())

    def all_valid(self):
        return self.exclude(self.expired_q())

    def expired_q(self):
        sent_threshold = now() - timedelta(days=settings.EMAIL_CONFIRMATION_EXPIRE_DAYS)
        return Q(sent__lt=sent_threshold)

    def delete_expired_confirmations(self):
        self.all_expired().delete()


email_confirmation_sent = Signal()


def _get_default_email_key():
    return get_random_string(64).lower()


class IssuerEmailConfirmation(models.Model):
    issuer = models.ForeignKey(
        Issuer, on_delete=models.CASCADE, related_name="email_confirmations"
    )
    created = models.DateTimeField(verbose_name="Créé le", default=now)
    sent = models.DateTimeField(verbose_name="Envoyée", null=True)
    key = models.CharField(
        verbose_name="Clé", max_length=64, unique=True, default=_get_default_email_key
    )

    objects = EmailConfirmationManager()

    @property
    def key_expired(self) -> bool:
        expiration_date = self.sent + timedelta(
            days=settings.EMAIL_CONFIRMATION_EXPIRE_DAYS
        )
        return expiration_date <= now()

    class Meta:
        verbose_name = "Confirmation d'email"
        verbose_name_plural = "Confirmations d'email"

    def __str__(self):
        return "Confirmation pour %s" % self.issuer.email

    @classmethod
    def for_issuer(cls, issuer) -> "IssuerEmailConfirmation":
        return cls._default_manager.create(issuer=issuer)

    def confirm(self) -> Optional[str]:
        if self.issuer.email_verified:
            return self.issuer.email

        if self.key_expired:
            return None

        self.issuer.email_verified = True
        self.issuer.save()

        return self.issuer.email

    def send(self, request: HttpRequest):
        self.sent = now()
        self.save()
        email_confirmation_sent.send(self.__class__, request=request, confirmation=self)


class Manager(PersonWithResponsibilities):
    address = models.TextField("Adresse", default="", blank=True)
    address_complement = models.CharField(
        "Complément d'adresse", max_length=255, default="", blank=True
    )
    zipcode = models.CharField("Code Postal", max_length=10, blank=True, null=True)
    city = models.CharField("Ville", max_length=255, default="", blank=True)

    city_insee_code = models.CharField(
        "Code INSEE de la ville", max_length=5, null=True, blank=True
    )

    department_insee_code = models.CharField(
        "Code INSEE du département", max_length=5, null=True, blank=True
    )

    is_aidant = models.BooleanField("C'est aussi un aidant", default=False, blank=True)

    conseiller_numerique = models.BooleanField(
        "Est un conseiller numérique", default=False, blank=True
    )

    habilitation_request = models.OneToOneField(
        "aidants_connect_web.HabilitationRequest",
        related_name="manger_request",
        null=True,
        blank=True,
        default=None,
        on_delete=models.CASCADE,
    )

    @cached_property
    def aidant(self):
        from aidants_connect_web.models import Aidant

        try:
            return Aidant.objects.get(email=self.email)
        except Aidant.DoesNotExist:
            return None

    class Meta:
        verbose_name = "Référent structure"
        verbose_name_plural = "Référents structure"
        constraints = (
            models.CheckConstraint(
                name="habilitation_request_null_when_manager_is_not_aidant",
                condition=models.Q(is_aidant=True)
                | models.Q(habilitation_request__isnull=True),
            ),
        )


class OrganisationRequest(models.Model):
    Status = RequestStatusConstants

    created_at = models.DateTimeField("Date création", auto_now_add=True)

    updated_at = models.DateTimeField("Date modification", auto_now=True)

    organisation = models.ForeignKey(
        "aidants_connect_web.Organisation",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    issuer = models.ForeignKey(
        Issuer,
        on_delete=models.CASCADE,
        related_name="organisation_requests",
        verbose_name="Demandeur",
    )

    manager = models.OneToOneField(
        Manager,
        on_delete=models.CASCADE,
        related_name="organisation",
        verbose_name="Référent",
        default=None,
        null=True,
    )

    uuid = models.UUIDField(
        "Identifiant de brouillon",
        default=_new_uuid,
        unique=True,
    )

    data_pass_id = models.IntegerField(
        "Numéro Datapass",
        null=True,
        default=None,
        unique=True,
    )

    status = models.CharField(
        "État",
        max_length=150,
        default=Status.NEW,
        choices=Status.choices,
    )

    type = models.ForeignKey(
        "aidants_connect_web.OrganisationType", null=True, on_delete=SET_NULL
    )

    type_other = models.CharField(
        "Type de structure si autre",
        blank=True,
        default="",
        max_length=200,
    )

    # Organisation
    name = models.TextField("Nom de la structure")
    siret = models.BigIntegerField("N° SIRET")
    invalid_siret = models.BooleanField("Siret Invalide", default=False)
    legal_category = models.CharField(
        "categorieJuridiqueUniteLegale", max_length=30, default="0"
    )
    address = models.TextField("Adresse")
    address_complement = models.CharField(
        "Complément d'adresse", max_length=255, blank=True, default=""
    )
    zipcode = models.CharField("Code Postal", max_length=10)
    city = models.CharField("Ville", max_length=255, blank=True)

    city_insee_code = models.CharField(
        "Code INSEE de la ville", max_length=5, null=True, blank=True
    )

    department_insee_code = models.CharField(
        "Code INSEE du département", max_length=5, null=True, blank=True
    )

    is_private_org = models.BooleanField("Structure privée", default=False)
    partner_administration = models.CharField(
        "Administration partenaire",
        blank=True,
        default="",
        max_length=200,
    )
    public_service_delegation_attestation = models.FileField(
        "Attestation de délégation de service public",
        blank=True,
        default="",
    )

    france_services_label = models.BooleanField(
        "Labellisation France Services", default=False
    )
    france_services_number = models.CharField(
        "Numéro d’immatriculation France Services",
        blank=True,
        default="",
        max_length=200,
    )

    web_site = models.URLField("Site web", blank=True, default="")

    mission_description = models.TextField(
        "Description des missions de la structure", blank=True, default=""
    )

    avg_nb_demarches = models.IntegerField(
        "Nombre moyen de démarches ou de dossiers traités par semaine",
        null=True,
        blank=True,
    )

    # Checkboxes
    cgu = models.BooleanField("J'accepte les CGU", default=False)
    not_free = models.BooleanField("La formation est payante", default=False)
    dpo = models.BooleanField("Le DPO est informé", default=False)
    professionals_only = models.BooleanField(
        "La structure ne contient que des aidants professionnels", default=False
    )
    without_elected = models.BooleanField(
        "Aucun élu n'est impliqué dans la structure", default=False
    )

    @property
    def is_draft(self):
        return RequestStatusConstants[self.status] == RequestStatusConstants.NEW

    @property
    def status_enum(self):
        return RequestStatusConstants[self.status]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse(
            "habilitation_organisation_view",
            kwargs={"issuer_id": self.issuer.issuer_id, "uuid": self.uuid},
        )

    def notify_issuer_request_submitted(self):
        text_message, html_message = render_email(
            "email/organisation_request_creation.mjml",
            {
                "url": build_url(self.get_absolute_url()),
                "organisation": self,
            },
        )

        send_mail(
            from_email=settings.EMAIL_ORGANISATION_REQUEST_FROM,
            recipient_list=[self.issuer.email],
            subject=settings.EMAIL_ORGANISATION_REQUEST_SUBMISSION_SUBJECT,
            message=text_message,
            html_message=html_message,
        )

    def notify_issuer_request_modified(self):
        text_message, html_message = render_email(
            "email/organisation_request_modifications_done.mjml",
            {
                "url": build_url(self.get_absolute_url()),
                "organisation": self,
            },
        )

        send_mail(
            from_email=settings.EMAIL_ORGANISATION_REQUEST_FROM,
            recipient_list=[self.issuer.email],
            subject=settings.EMAIL_ORGANISATION_REQUEST_MODIFICATION_SUBJECT,
            message=text_message,
            html_message=html_message,
        )

    def prepare_request_for_ac_validation(self, form_data: dict):
        if self.manager:
            matching_aidant: AidantRequest = self.aidant_requests.filter(
                email__iexact=self.manager.email
            ).first()

            if matching_aidant:
                self.manager.conseiller_numerique = matching_aidant.conseiller_numerique
                self.manager.is_aidant = True
                self.manager.save()
                matching_aidant.delete()

        self.cgu = form_data["cgu"]
        self.not_free = form_data["not_free"]
        self.dpo = form_data["dpo"]
        self.professionals_only = form_data["professionals_only"]
        self.without_elected = form_data["without_elected"]
        if self.status == RequestStatusConstants.NEW.name:
            self.status = RequestStatusConstants.AC_VALIDATION_PROCESSING.name
            self.data_pass_id = int(f"{self.zipcode[:3]}{generate_new_datapass_id()}")
            self.save()
            self.notify_issuer_request_submitted()
        if self.status == RequestStatusConstants.CHANGES_REQUIRED.name:
            self.status = RequestStatusConstants.AC_VALIDATION_PROCESSING.name
            self.save()
            self.notify_issuer_request_modified()

    @transaction.atomic
    def go_in_waiting_again(self):
        self.status = RequestStatusConstants.AC_VALIDATION_PROCESSING.name
        self.save()

    @transaction.atomic
    def accept_request_and_create_organisation(self):
        # Local import to avoid circular imports
        from aidants_connect_web.models import (
            Aidant,
            HabilitationRequest,
            Organisation,
            OrganisationType,
        )

        if self.status != RequestStatusConstants.AC_VALIDATION_PROCESSING.name:
            return False

        try:
            organisation_type, _ = OrganisationType.objects.get_or_create(
                name=(self.type_other if self.type_other else self.type)
            )
            organisation = Organisation.objects.create(
                name=self.name,
                type=organisation_type,
                siret=self.siret,
                address=self.address,
                address_complement=self.address_complement,
                zipcode=self.zipcode,
                city=self.city,
                city_insee_code=self.city_insee_code,
                department_insee_code=self.department_insee_code,
                data_pass_id=self.data_pass_id,
            )
        except IntegrityError:
            raise Organisation.AlreadyExists(
                "Il existe déjà une organisation portant le n° datapass "
                f"{self.data_pass_id}."
            )

        self.organisation = organisation
        self.status = RequestStatusConstants.VALIDATED.name
        self.save()

        responsable_query = Aidant.objects.filter(username__iexact=self.manager.email)

        if not responsable_query.exists():
            responsable = Aidant.objects.create(
                first_name=self.manager.first_name,
                last_name=self.manager.last_name,
                email=self.manager.email,
                username=self.manager.email,
                phone=self.manager.phone,
                profession=self.manager.profession,
                organisation=organisation,
                can_create_mandats=False,
            )

            responsable.responsable_de.add(organisation)
            responsable.save()
        else:
            responsable = responsable_query[0]
            responsable.responsable_de.add(organisation)
            if responsable.has_a_totp_device:
                self.status = RequestStatusConstants.CLOSED.name
                self.save()
            responsable.save()

        self.create_aidants(organisation)

        if self.manager.is_aidant:
            (
                self.manager.habilitation_request,
                _,
            ) = HabilitationRequest.objects.get_or_create(
                email=self.manager.email,
                organisation=organisation,
                defaults=dict(
                    origin=HabilitationRequest.ORIGIN_HABILITATION,
                    first_name=self.manager.first_name,
                    last_name=self.manager.last_name,
                    profession=self.manager.profession,
                    conseiller_numerique=self.manager.conseiller_numerique,
                    status=ReferentRequestStatuses.STATUS_PROCESSING,
                ),
            )
            self.manager.save(update_fields=("habilitation_request",))

        return True

    @transaction.atomic
    def create_aidants(self, organisation: "Organisation"):
        # Local import to avoid circular imports
        from aidants_connect_web.models import HabilitationRequest

        for aidant in self.aidant_requests.all():
            hr, _ = HabilitationRequest.objects.get_or_create(
                email=aidant.email,
                organisation=organisation,
                defaults=dict(
                    origin=HabilitationRequest.ORIGIN_HABILITATION,
                    first_name=aidant.first_name,
                    last_name=aidant.last_name,
                    profession=aidant.profession,
                    conseiller_numerique=aidant.conseiller_numerique,
                    status=ReferentRequestStatuses.STATUS_PROCESSING,
                ),
            )
            aidant.habilitation_request = hr
            aidant.save(update_fields=("habilitation_request",))

    def refuse_request(self):
        if self.status != RequestStatusConstants.AC_VALIDATION_PROCESSING.name:
            return False
        self.status = RequestStatusConstants.REFUSED.name
        self.save()
        return True

    def require_changes_request(self):
        if self.status != RequestStatusConstants.AC_VALIDATION_PROCESSING.name:
            return False
        self.status = RequestStatusConstants.CHANGES_REQUIRED.name
        self.save()
        return True

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    (
                        ~Q(type_id=RequestOriginConstants.OTHER.value)
                        & Q(type_other__isnull_or_blank=True)
                    )
                    | (
                        Q(type_id=RequestOriginConstants.OTHER.value)
                        & Q(type_other__isnull_or_blank=False)
                    )
                ),
                name="type_other_correctly_set",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        Q(is_private_org=True)
                        & Q(partner_administration__isnull_or_blank=False)
                    )
                    | (
                        Q(is_private_org=False)
                        & Q(partner_administration__isnull_or_blank=True)
                    )
                ),
                name="partner_administration_if_org_is_private",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        Q(france_services_label=True)
                        & Q(france_services_number__isnull_or_blank=False)
                    )
                    | (
                        Q(france_services_label=False)
                        & Q(france_services_number__isnull_or_blank=True)
                    )
                ),
                name="immatriculation_number_if_france_services_label",
            ),
            models.CheckConstraint(
                condition=Q(status=RequestStatusConstants.NEW.name)
                | (~Q(status=RequestStatusConstants.NEW.name) & Q(cgu=True)),
                name="cgu_checked",
            ),
            models.CheckConstraint(
                condition=Q(status=RequestStatusConstants.NEW.name)
                | (~Q(status=RequestStatusConstants.NEW.name) & Q(not_free=True)),
                name="not_free_checked",
            ),
            models.CheckConstraint(
                condition=Q(status=RequestStatusConstants.NEW.name)
                | (~Q(status=RequestStatusConstants.NEW.name) & Q(dpo=True)),
                name="dpo_checked",
            ),
            models.CheckConstraint(
                condition=Q(status=RequestStatusConstants.NEW.name)
                | (
                    ~Q(status=RequestStatusConstants.NEW.name)
                    & Q(professionals_only=True)
                ),
                name="professionals_only_checked",
            ),
            models.CheckConstraint(
                condition=Q(status=RequestStatusConstants.NEW.name)
                | (
                    ~Q(status=RequestStatusConstants.NEW.name) & Q(without_elected=True)
                ),
                name="without_elected_checked",
            ),
            models.CheckConstraint(
                condition=Q(status=RequestStatusConstants.NEW.name)
                | (
                    ~Q(status=RequestStatusConstants.NEW.name)
                    & Q(manager__isnull=False)
                ),
                name="manager_set",
            ),
        ]
        verbose_name = "Demande d’habilitation"
        verbose_name_plural = "Demandes d’habilitation"


class AidantRequest(Person):
    organisation = models.ForeignKey(
        OrganisationRequest,
        on_delete=models.CASCADE,
        related_name="aidant_requests",
    )

    conseiller_numerique = models.BooleanField(
        "Est un conseiller numérique", default=False
    )

    habilitation_request = models.OneToOneField(
        "aidants_connect_web.HabilitationRequest",
        related_name="aidant_request",
        null=True,
        default=None,
        blank=True,
        on_delete=models.CASCADE,
    )

    @property
    def is_draft(self):
        return self.organisation.is_draft

    @property
    def uuid(self):
        return self.organisation.uuid

    class Meta:
        verbose_name = "aidant à habiliter"
        verbose_name_plural = "aidants à habiliter"
        unique_together = (("email", "organisation"),)


class RequestMessage(models.Model):
    organisation = models.ForeignKey(
        OrganisationRequest,
        on_delete=models.CASCADE,
        related_name="messages",
    )

    sender = models.CharField(
        "Expéditeur", max_length=20, choices=MessageStakeholders.choices
    )
    content = models.TextField("Message")

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Message {self.id}"

    class Meta:
        verbose_name = "message"
        ordering = ("created_at",)

    def send_message_email(self):
        text_message, html_message = render_email(
            "email/new_message_received.mjml",
            {
                "url": build_url(self.organisation.get_absolute_url()),
                "organisation": self.organisation,
                "message": self,
            },
        )

        send_mail(
            from_email=settings.EMAIL_ORGANISATION_REQUEST_FROM,
            recipient_list=[self.organisation.issuer.email],
            subject=settings.EMAIL_NEW_MESSAGE_RECEIVED_SUBJECT,
            message=text_message,
            html_message=html_message,
        )

    def save(self, *args, **kwargs):
        if not self.pk and self.sender == "AC":
            self.send_message_email()
        return super(RequestMessage, self).save(*args, **kwargs)


def _default_expiraton_date():
    return now() + timedelta(days=1)


class AddressAPIResultQuerySet(models.QuerySet):
    def expired(self):
        return self.filter(expiraton_date__lt=now())
