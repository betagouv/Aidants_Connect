from __future__ import annotations

import logging
from datetime import timedelta
from typing import Collection, Optional

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractUser, UserManager
from django.core.files import File
from django.db import models
from django.db.models import Count, Exists, OuterRef, Q
from django.db.models.functions import TruncMonth
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.text import slugify
from django.utils.timezone import now

from dateutil.relativedelta import relativedelta
from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from aidants_connect_common.constants import JournalActionKeywords

from ..constants import OTP_APP_DEVICE_NAME
from .mandat import Autorisation, Mandat
from .organisation import Organisation
from .usager import Usager

logger = logging.getLogger()


class AidantManager(UserManager):
    def active(self):
        return self.filter(is_active=True)

    def not_connected_recently(self):
        return self.active().filter(
            last_login__lte=timezone.now() - relativedelta(months=5)
        )

    def without_activity_for_90_days(self):
        return self.filter(self.q_without_activity_for_90_days())

    def deactivation_warnable(self):
        return self.not_connected_recently().filter(
            deactivation_warning_at=None,
            can_create_mandats=True,
            carte_totp__created_at__lte=timezone.now() - relativedelta(months=5),
        )

    def deactivable(self):
        return self.not_connected_recently().filter(
            deactivation_warning_at__lt=timezone.now() - relativedelta(months=1)
        )

    def q_without_activity_for_90_days(self):
        # Aidants actifs ayant déjà eu une activité, mais aucune depuis 90 jours.
        from .journal import Journal

        activity = Journal.objects.filter(
            aidant=OuterRef("pk"),
            action__in=JournalActionKeywords.activity_tracking_actions,
        )
        recent_activity = activity.filter(creation_date__gt=now() - timedelta(days=90))
        return (
            Q(is_active=True, referent_non_aidant=False)
            & Q(Exists(activity))
            & ~Q(Exists(recent_activity))
        )

    def __normalize_fields(self, extra_fields: dict):
        for field_name in extra_fields.keys():
            field = self.model._meta.get_field(field_name)
            field_value = extra_fields[field_name]

            if field.many_to_many and isinstance(field_value, str):
                extra_fields[field_name] = [pk.strip() for pk in field_value.split(",")]
            if field.many_to_one and not isinstance(
                field_value, field.remote_field.model
            ):
                field_value = (
                    int(field_value)
                    if not isinstance(field_value, int)
                    else field_value
                )
                extra_fields[field_name] = field.remote_field.model(field_value)

    def create_user(self, username, email=None, password=None, **extra_fields):
        self.__normalize_fields(extra_fields)
        return super().create_user(username, email, password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        self.__normalize_fields(extra_fields)
        return super().create_superuser(username, email, password, **extra_fields)

    @classmethod
    def normalize_email(cls, email):
        return super().normalize_email(email).lower()

    def create(self, **kwargs):
        if email := kwargs.get("email"):
            email = email.strip().lower()
            kwargs["email"] = email
            if (
                not (username := kwargs.get("username"))
                or username.strip().lower() == email
            ):
                kwargs["username"] = email

        return super().create(**kwargs)


class AidantType(models.Model):
    name = models.CharField("Nom", max_length=350)

    def __str__(self):
        return f"{self.name}"


class Aidant(AbstractUser):
    profession = models.TextField(blank=True)
    phone = models.TextField("Téléphone", blank=True)

    aidant_type = models.ForeignKey(
        AidantType,
        on_delete=models.SET_NULL,
        verbose_name="Type d'aidant",
        null=True,
        blank=True,
    )

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.CASCADE,
        verbose_name="Organisation courante",
        related_name="current_aidants",
    )
    organisations = models.ManyToManyField(
        Organisation,
        verbose_name="Membre des organisations",
        related_name="aidants",
    )
    responsable_de = models.ManyToManyField(
        Organisation, related_name="responsables", blank=True
    )
    can_create_mandats = models.BooleanField(
        default=True,
        verbose_name="Aidant - Peut créer des mandats",
        help_text=(
            "Précise si l’utilisateur peut accéder à l’espace aidant "
            "pour créer des mandats."
        ),
    )
    referent_non_aidant = models.BooleanField(
        default=False,
        verbose_name="Référent non-aidant - Ne peut pas créer de mandat",
        help_text=(
            "Ne pas pas accéder à l'espace Aidant. Ce champ est incompatible avec "
            "le champ « Aidant - Peut créer des mandats »"
        ),
    )
    conseiller_numerique = models.BooleanField(
        default=False, verbose_name="L'aidant est conseiller numérique"
    )

    validated_cgu_version = models.TextField(null=True)

    created_at = models.DateTimeField("Date de création", auto_now_add=True, null=True)
    updated_at = models.DateTimeField("Date de modification", auto_now=True, null=True)
    deactivation_warning_at = models.DateTimeField(
        "Date d'envoi de l’email d’alerte de désactivation", null=True, default=None
    )
    activity_tracking_warning_at = models.DateTimeField(
        "Date d'envoi de l’email de suivi utilisation du service",
        null=True,
        default=None,
    )

    created_by_fne = models.BooleanField("Création FNE", default=False)
    id_fne = models.CharField(
        "ID FNE", max_length=255, null=True, blank=True, editable=False
    )

    is_of_user = models.BooleanField(
        "Est un utilisateur Organisme de Formation", default=False
    )

    is_cdd_user = models.BooleanField(
        "Est un utilisateur Caisse des dépots", default=False
    )

    is_of_admin = models.BooleanField(
        "Est un administrateur Organisme de Formation", default=False
    )

    is_admin_metier = models.BooleanField("Est un administrateur métier", default=False)
    objects = AidantManager()

    attestation = models.FileField(
        "Attestation AidantConnect", upload_to="attestation", null=True, blank=True
    )

    REQUIRED_FIELDS = AbstractUser.REQUIRED_FIELDS + ["organisation"]

    class Meta:
        verbose_name = "aidant"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(referent_non_aidant=False)
                    | Q(referent_non_aidant=True, can_create_mandats=False)
                ),
                name="referent_non_aidant_and_can_create_mandats_incompatible",
            ),
            # models.CheckConstraint(
            #     condition=(
            #          Q(is_of_user=False, can_create_mandats=True)
            #     ),
            #     name="is_of_user_and_can_create_mandats_incompatible",
            # ),
            # models.CheckConstraint(
            #     condition=(
            #         Q(is_of_user=False, referent_non_aidant=True)
            #     ),
            #     name="is_of_user_and_is_referent_incompatible",
            # )
        ]

    def __str__(self):
        full_name = f"{self.first_name} {self.last_name}".strip()
        return full_name if full_name else self.username

    def ordered_organisations(self):
        return self.organisations.order_by("name")

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.organisations.add(*{*self.responsable_de.all(), self.organisation})

    def generate_attestation(self):

        if self.attestation and self.attestation.storage.exists(self.attestation.name):
            return

        month_list = [
            "janvier",
            "février",
            "mars",
            "avril",
            "mai",
            "juin",
            "juillet",
            "août",
            "septembre",
            "octobre",
            "novembre",
            "décembre",
        ]
        formation_month = month_list[self.created_at.month - 1]
        str_formation_date = (
            f"{self.created_at.day} {formation_month} {self.created_at.year}"
        )
        str_name = f"{self.first_name.lower().title()} {self.last_name.upper()}".strip()
        str_file_name = slugify(str_name)
        pdfmetrics.registerFont(
            TTFont("mariannethin", "attestation/Marianne-ThinItalic.ttf")
        )
        pdfmetrics.registerFont(TTFont("spectralblod", "attestation/Spectral-Bold.ttf"))
        overlay_name = f"attestation/{str_file_name}_{self.id}.pdf"
        output_name = (
            f"attestation/CertificatHabilitationAidantsConnect_{str_file_name}.pdf"
        )
        c = canvas.Canvas(overlay_name)
        c.setFont("spectralblod", 40)
        x_name = settings.ATTESTATION_X_NAME
        y_name = settings.ATTESTATION_Y_NAME
        c.drawString(x_name, y_name, str_name)
        c.setFont("mariannethin", 10)
        x_date = settings.ATTESTATION_X_DATE
        y_date = settings.ATTESTATION_Y_DATE
        c.drawString(x_date, y_date, str_formation_date)
        c.save()
        reader = PdfReader(settings.ATTESTATION_TEMPLATE_NAME)
        overlay = PdfReader(overlay_name)
        writer = PdfWriter()
        for i, page in enumerate(reader.pages):
            if i < len(overlay.pages):
                page.merge_page(overlay.pages[i])
            writer.add_page(page)
        with open(output_name, "wb") as f:
            writer.write(f)

        with open(output_name, "rb") as f:
            self.attestation.save(
                f"CertificatHabilitationAidantsConnect_{str_file_name}.pdf", File(f)
            )

    def deactivate(self):
        self.is_active = False
        self.save(update_fields={"is_active"})

    def get_full_name(self):
        return str(self)

    def get_valid_autorisation(self, demarche, usager):
        """
        :param demarche:
        :param usager:
        :return: Autorisation object if this aidant may perform the specified `demarche`
        for the specified `usager`, `None` otherwise.`
        """
        try:
            return (
                Autorisation.objects.active()
                .for_demarche(demarche)
                .for_usager(usager)
                .visible_by(self)
                .get()
            )
        except Autorisation.DoesNotExist:
            return None

    def get_usagers(self):
        """
        :return: a queryset of usagers who have at least one autorisation
        (active or expired) with the aidant's organisation.
        """
        return Usager.objects.visible_by(self).distinct()

    def get_usager(self, usager_id):
        """
        :return: an usager or `None` if the aidant isn't allowed
        by an autorisation to access this usager.
        """
        try:
            return self.get_usagers().get(pk=usager_id)
        except Usager.DoesNotExist:
            return None

    def get_usagers_with_active_autorisation(self):
        """
        :return: a queryset of usagers who have an active autorisation
        with the aidant's organisation.
        """
        active_mandats = Mandat.objects.filter(organisation=self.organisation).active()
        user_list = active_mandats.values_list("usager", flat=True)
        return Usager.objects.filter(pk__in=user_list)

    def get_autorisations(self):
        """
        :return: a queryset of autorisations visible by this aidant.
        """
        return Autorisation.objects.visible_by(self).distinct()

    def get_autorisations_for_usager(self, usager):
        """
        :param usager:
        :return: a queryset of the specified usager's autorisations.
        """
        return self.get_autorisations().for_usager(usager)

    def get_active_autorisations_for_usager(self, usager):
        """
        :param usager:
        :return: a queryset of the specified usager's active autorisations
        that are visible by this aidant.
        """
        return self.get_autorisations_for_usager(usager).active()

    def get_inactive_autorisations_for_usager(self, usager):
        """
        :param usager:
        :return: a queryset of the specified usager's inactive (expired or revoked)
        autorisations that are visible by this aidant.
        """
        return self.get_autorisations_for_usager(usager).inactive()

    def get_active_demarches_for_usager(self, usager):
        """
        :param usager:
        :return: a list of demarches the usager has active autorisations for
        in this aidant's organisation.
        """
        return self.get_active_autorisations_for_usager(usager).values_list(
            "demarche", flat=True
        )

    def get_supports_number(self):
        return (
            self.journal_entries.filter(
                action__in=[
                    JournalActionKeywords.FRANCECONNECT_USAGER,
                    JournalActionKeywords.CREATE_ATTESTATION,
                    JournalActionKeywords.CREATE_AUTORISATION,
                    JournalActionKeywords.USE_AUTORISATION,
                    JournalActionKeywords.INIT_RENEW_MANDAT,
                ]
            )
            .distinct()
            .count()
        )

    def get_supports_number_for_current_month(self):
        return (
            self.journal_entries.filter(
                creation_date__month=timezone.now().month,
                creation_date__year=timezone.now().year,
                action__in=[
                    JournalActionKeywords.FRANCECONNECT_USAGER,
                    JournalActionKeywords.CREATE_ATTESTATION,
                    JournalActionKeywords.CREATE_AUTORISATION,
                    JournalActionKeywords.USE_AUTORISATION,
                    JournalActionKeywords.INIT_RENEW_MANDAT,
                ],
            )
            .distinct()
            .count()
        )

    def get_supports_number_last_six_months(self):
        # Actions par mois calendaire sur six mois : clé 0 = mois M-5 (compté dès
        # son 1er jour), clé 5 = mois courant, 0 pour un mois sans action.
        six_months_ago = timezone.localtime().replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        ) - relativedelta(months=5)
        qs_actions_per_month = (
            self.journal_entries.filter(
                action__in=[
                    JournalActionKeywords.FRANCECONNECT_USAGER,
                    JournalActionKeywords.CREATE_ATTESTATION,
                    JournalActionKeywords.CREATE_AUTORISATION,
                    JournalActionKeywords.USE_AUTORISATION,
                    JournalActionKeywords.INIT_RENEW_MANDAT,
                ]
            )
            .filter(creation_date__gte=six_months_ago)
            .annotate(month=TruncMonth("creation_date"))
            .values("month")
            .annotate(count=Count("id"))
            .order_by("month")
        )

        actions_per_month = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        for row in qs_actions_per_month:
            month = timezone.localtime(row["month"])
            offset = (month.year - six_months_ago.year) * 12 + (
                month.month - six_months_ago.month
            )
            actions_per_month[offset] = row["count"]

        return actions_per_month

    def get_last_action_timestamp(self):
        """
        :return: the timestamp of this aidant's last logged action or `None`.
        """
        try:
            return self.journal_entries.last().creation_date
        except AttributeError:
            return None

    def get_journal_create_attestation(self, access_token):
        """
        :return: the corresponding 'create_attestation' Journal entry initiated
        by the aidant
        """
        journal_create_attestation = self.journal_entries.filter(
            action=JournalActionKeywords.CREATE_ATTESTATION,
            access_token=access_token,
        ).last()
        return journal_create_attestation

    def is_in_organisation(self, organisation: Organisation):
        return self.organisations.filter(pk=organisation.id).exists()

    def is_responsable_of_organisation(self, organisation: Organisation):
        return self.responsable_de.filter(pk=organisation.id).exists()

    def is_responsable_structure(self):
        """
        :return: True if the Aidant is référent of at least one organisation
        """
        return self.responsable_de.count() >= 1

    def can_manage_aidant(self, aidant: Aidant | int | None):
        """
        :return: True if the current object is responsible for at least one of aidant's
        organisations and this organisation is currently selected for the current
        object
        """
        return Organisation.objects.filter(
            pk=self.organisation.pk, responsables__in=[self], aidants__in=[aidant]
        ).exists()

    def must_validate_cgu(self):
        return self.validated_cgu_version != settings.CGU_CURRENT_VERSION

    @cached_property
    def get_course_type(self):
        from .other_models import (
            HabilitationRequest,
            HabilitationRequestCourseType,
            ReferentRequestStatuses,
        )

        hr = HabilitationRequest.objects.filter(
            email=self.email, status=ReferentRequestStatuses.STATUS_VALIDATED
        ).first()

        if hr:
            match hr.course_type:
                case HabilitationRequestCourseType.P2P:
                    return HabilitationRequestCourseType.P2P.label
                case HabilitationRequestCourseType.CLASSIC:
                    return HabilitationRequestCourseType.CLASSIC.label
        return ""

    @cached_property
    def has_a_totp_device(self):
        return self.totpdevice_set.filter(confirmed=True).exists()

    @cached_property
    def has_a_totp_device_confirmed_or_not(self):
        return self.totpdevice_set.exists()

    @cached_property
    def has_a_carte_totp(self) -> bool:
        return hasattr(self, "carte_totp")

    @cached_property
    def has_otp_app(self) -> bool:
        return self.totpdevice_set.filter(name=OTP_APP_DEVICE_NAME % self.pk).exists()

    @cached_property
    def number_totp_card(self) -> str:
        if self.has_a_carte_totp:
            return self.carte_totp.serial_number
        return "Pas de Carte"

    @cached_property
    def connexion_mode(self) -> str:
        from .other_models import HabilitationRequest

        hr = (
            HabilitationRequest.objects.filter(email=self.email)
            .exclude(connexion_mode="")
            .first()
        )
        if hr:
            return hr.connexion_mode_label
        return ""

    def remove_from_organisation(self, organisation: Organisation) -> Optional[bool]:
        if not self.is_in_organisation(organisation):
            return None

        if self.organisations.count() == 1:
            self.deactivate()
            return self.is_active

        self.organisations.remove(organisation)

        if self.is_responsable_of_organisation(organisation):
            self.responsable_de.remove(organisation)

        if not self.is_in_organisation(self.organisation):
            self.organisation = self.organisations.order_by("id").first()
            self.save()

        from aidants_connect_web.signals import aidants__organisations_changed

        aidants__organisations_changed.send(
            sender=self.__class__,
            instance=self,
            diff={"removed": [organisation], "added": []},
        )

        return self.is_active

    def set_organisations(self, organisations: Collection[Organisation]):
        if len(organisations) == 0:
            # Request to remove all organisation and add none
            raise ValueError("Can't remove all the organisations from aidant")

        current = set(self.organisations.all())
        future = set(organisations)
        to_remove = current - future
        to_add = future - current

        if len(to_add) == 0 and len(to_remove) == 0:
            # Nothing to do!
            return self.is_active

        if len(to_add) > 0:
            self.organisations.add(*to_add)
        if len(to_remove) > 0:
            self.organisations.remove(*to_remove)

        if not self.is_in_organisation(self.organisation):
            self.organisation = self.organisations.order_by("id").first()
            self.save()

        from aidants_connect_web.signals import aidants__organisations_changed

        aidants__organisations_changed.send(
            sender=self.__class__,
            instance=self,
            diff={
                "removed": sorted(to_remove, key=lambda org: org.pk),
                "added": sorted(to_add, key=lambda org: org.pk),
            },
        )

        return self.is_active


class UserFingerprint(models.Model):
    user = models.ForeignKey(get_user_model(), on_delete=models.CASCADE)
    ip_address = models.GenericIPAddressField(null=True)
    user_agent = models.CharField(max_length=255)
    parsed_user_agent = models.JSONField()
    login_time = models.DateTimeField(auto_now=True)


class MobileAskingUser(models.Model):
    created_at = models.DateTimeField("Date de création", auto_now_add=True, null=True)
    updated_at = models.DateTimeField("Date de modification", auto_now=True, null=True)
    user = models.ForeignKey(get_user_model(), on_delete=models.CASCADE)
    user_padding = models.CharField(max_length=16, editable=True, null=True, blank=True)
    user_mobile = models.CharField(max_length=20, null=True, blank=True)


class FirstConnexionManagerInfo(models.Model):
    created_at = models.DateTimeField("Date de création", auto_now_add=True, null=True)
    updated_at = models.DateTimeField("Date de modification", auto_now=True, null=True)
    user = models.ForeignKey(get_user_model(), on_delete=models.CASCADE)
    user_secret = models.CharField(max_length=16, editable=True, null=True, blank=True)
    already_used = models.BooleanField(default=False)
