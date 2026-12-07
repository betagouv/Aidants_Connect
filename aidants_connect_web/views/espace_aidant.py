from logging import getLogger

from django.conf import settings
from django.contrib import messages as django_messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import redirect
from django.templatetags.static import static
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views.generic import FormView, TemplateView, View
from django.views.generic.edit import BaseFormView

from aidants_connect_common.templatetags.ac_common import mailto_href
from aidants_connect_web.forms import SwitchMainAidantOrganisationForm, ValidateCGUForm
from aidants_connect_web.models import Aidant, Journal, Notification

logger = getLogger()


@method_decorator(login_required, name="dispatch")
class GenerateFormationAttestation(View):
    def get(self, request, *args, **kwargs):
        aidant = request.user
        aidant.generate_attestation()
        return HttpResponse(
            aidant.attestation.read(),
            content_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{aidant.attestation.name}"'  # noqa: E501
            },
        )


@method_decorator(login_required, name="dispatch")
class Home(TemplateView):
    template_name = "aidants_connect_web/espace_aidant/home.html"

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        self.user: Aidant = self.request.user
        self.tiles_heading_tag = "h4"

    def get_context_data(self, **kwargs):
        kwargs.update(
            {
                "aidant": self.user,
                "notifications": Notification.objects.get_displayable_for_user(
                    self.user
                ),
                "main_tiles": self.get_main_tiles(),
                "resources_tiles": self.get_resources_tiles(),
                "sandbox_url": settings.SANDBOX_URL,
            }
        )
        return super().get_context_data(**kwargs)

    def get_main_tiles(self):
        email_body = (
            f"Bonjour, je suis {self.user.get_full_name()}, de la structure "
            f"{self.user.organisation}, j’aimerais que vous me rappeliez afin de "
            "résoudre mon problème (description du problème), voici mon numéro "
            "(numéro de téléphone)"
        )

        common_infos = {
            "extra_classes": "fr-tile--horizontal fr-tile--sm",
            "heading_tag": "h2",
        }

        nb_lieux = self.user.lieux_intervention.count()
        lieux_counter = (
            "Aucun lieu renseigné"
            if nb_lieux == 0
            else f"{nb_lieux} lieu" + ("x" if nb_lieux > 1 else "")
        )

        return [
            {
                **common_infos,
                "title": "Créer un mandat",
                "url": reverse("espace_aidant:new_mandat"),
                "svg_path": static(
                    "dsfr/dist/artwork/pictograms/document/document-add.svg"
                ),
            },
            {
                **common_infos,
                "id": "view-mandats",
                "title": "Accéder aux mandats",
                "url": reverse("espace_aidant:usagers"),
                "svg_path": static("dsfr/dist/artwork/pictograms/digital/search.svg"),
            },
            {
                **common_infos,
                "id": "view-lieux-intervention",
                "title": "Lieux d’intervention",
                "description": lieux_counter,
                "url": reverse("espace_aidant:lieux_intervention"),
                "svg_path": static("dsfr/dist/artwork/pictograms/map/map.svg"),
            },
            {
                **common_infos,
                "title": "Contacter lʼéquipe",
                "url": mailto_href(
                    recipient="contact@aidantsconnect.beta.gouv.fr",
                    subject="sos",
                    body=email_body,
                ),
                "svg_path": static(
                    "dsfr/dist/artwork/pictograms/digital/mail-send.svg"
                ),
            },
        ]

    def get_resources_tiles(self):
        tiles = {
            "Bien démarrer et m’entraîner": [
                {
                    "title": "Guide d'utilisation Aidants Connect",
                    "link": "https://docs.numerique.gouv.fr/docs/56f0ea3c-89b9-4194-9490-94dcb5726c9f/",  # noqa: E501
                    "new_tab": True,
                    "heading_tag": self.tiles_heading_tag,
                },
                {
                    "title": "Tutoriel interactif",
                    "link": settings.EMAIL_WELCOME_AIDANT_TUTORIEL_INTERACTIF,
                    "description": "",
                    "new_tab": True,
                    "heading_tag": self.tiles_heading_tag,
                },
                *(
                    []
                    if not settings.SANDBOX_URL
                    else [
                        {
                            "title": "Site bac à sable",
                            "link": settings.SANDBOX_URL,
                            "description": f"{settings.SANDBOX_URL}",
                            "new_tab": True,
                            "heading_tag": self.tiles_heading_tag,
                        }
                    ]
                ),
            ],
        }

        return tiles


@method_decorator(login_required, name="dispatch")
class ValidateCGU(FormView):
    template_name = "aidants_connect_web/espace_aidant/validate_cgu.html"
    form_class = ValidateCGUForm
    success_url = reverse_lazy("espace_aidant:home")

    def dispatch(self, request, *args, **kwargs):
        self.aidant: Aidant = request.user
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        kwargs["aidant"] = self.aidant
        return super().get_context_data(**kwargs)

    def form_valid(self, form):
        self.aidant.validated_cgu_version = settings.CGU_CURRENT_VERSION
        self.aidant.save(update_fields={"validated_cgu_version"})
        django_messages.success(
            self.request, "Les CGU Aidants Connect ont été validées avec succès."
        )
        return super().form_valid(form)


@method_decorator(login_required, name="dispatch")
class SwitchMainOrganisation(BaseFormView):
    form_class = SwitchMainAidantOrganisationForm
    success_url = reverse_lazy("espace_aidant:home")
    next_url = None

    def dispatch(self, request, *args, **kwargs):
        self.aidant: Aidant = request.user
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        return redirect("espace_aidant:home")

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "aidant": self.aidant}

    def form_invalid(self, form):
        django_messages.error(
            self.request,
            "Erreur : il est impossible de sélectionner cette organisation.",
        )

        logger.error(
            f"Failed to select organisation with ID {form.data['organisation']} "
            f"for aidant {self.aidant} with error(s) {form.errors!r}"
        )

        self.next_url = form.cleaned_data["next_url"]
        return HttpResponseRedirect(self.get_success_url())

    def form_valid(self, form):
        with transaction.atomic():
            previous_org = self.aidant.organisation
            self.aidant.organisation = form.cleaned_data["organisation"]
            self.aidant.save(update_fields={"organisation"})
            Journal.log_switch_organisation(self.aidant, previous_org)

        django_messages.success(
            self.request,
            f"L'organisation {self.aidant.organisation.name} "
            "a été sélectionnée avec succès.",
        )

        self.next_url = form.cleaned_data["next_url"]
        return super().form_valid(form)

    def get_success_url(self):
        return self.next_url or super().get_success_url()
