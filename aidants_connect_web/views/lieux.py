from logging import getLogger

from django.contrib import messages as django_messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_POST
from django.views.generic import DeleteView, DetailView, FormView, ListView, UpdateView

from aidants_connect_web.forms import LieuInterventionForm
from aidants_connect_web.models import Aidant, LieuIntervention
from aidants_connect_web.models.lieu import infos_depuis_siret

logger = getLogger()


@login_required
def lieu_intervention_siret_lookup(request):
    """
    JSON endpoint called by the search button for the SIRET field:
    returns the name and address of the establishment found in the SIRENE database.
    """
    siret = (request.GET.get("siret") or "").replace(" ", "")
    if not (siret.isdigit() and len(siret) == 14):
        return JsonResponse(
            {"error": "Le numéro de SIRET doit comporter 14 chiffres."}, status=400
        )
    infos = infos_depuis_siret(siret)
    if not infos:
        return JsonResponse(
            {"error": "Aucun établissement trouvé pour ce numéro de SIRET."},
            status=404,
        )
    data = dict(infos)
    lieu = (
        LieuIntervention.objects.filter(siret=siret).prefetch_related("aidants").first()
    )
    if lieu:
        data["lieu_existant"] = {
            "id": lieu.pk,
            "nom": lieu.nom,
            "typologie": lieu.get_typologie_display(),
            "adresse": lieu.display_adresse,
            "aidants_count": lieu.aidants.count(),
        }
    return JsonResponse(data)


@login_required
@require_POST
def lieu_intervention_toggle_cartographie(request, pk: int):
    """Toggles the visibility of the location on the national map."""
    lieu = get_object_or_404(LieuIntervention.objects.pour_aidant(request.user), pk=pk)
    lieu.visible_sur_cartographie = not lieu.visible_sur_cartographie
    lieu.save(update_fields=["visible_sur_cartographie"])
    if lieu.visible_sur_cartographie:
        django_messages.success(
            request,
            f"Le lieu « {lieu.nom} » est désormais visible sur la cartographie "
            "nationale.",
        )
    else:
        django_messages.success(
            request,
            f"Le lieu « {lieu.nom} » n’est plus visible sur la cartographie "
            "nationale.",
        )
    return redirect("espace_aidant:lieu_intervention_detail", pk=lieu.pk)


@method_decorator(login_required, name="dispatch")
class LieuxInterventionListView(ListView):
    template_name = "aidants_connect_web/espace_aidant/lieux/list.html"
    context_object_name = "lieux"

    def get_queryset(self):
        return (
            LieuIntervention.objects.pour_aidant(self.request.user)
            .prefetch_related("aidants")
            .order_by("-updated_at")
        )


@method_decorator(login_required, name="dispatch")
class LieuInterventionCreateView(FormView):
    template_name = "aidants_connect_web/espace_aidant/lieux/form.html"
    form_class = LieuInterventionForm

    def dispatch(self, request, *args, **kwargs):
        self.aidant: Aidant = request.user
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        # "I work here" button: direct attachment to an existing location,
        # even if the rest of the form is not (yet) valid. We check that the
        # posted location matches the input (SIRET or name + address).
        attach_to = request.POST.get("attach_to", "")
        if attach_to:
            lieu = None
            if attach_to.isdigit():
                lieu = (
                    LieuIntervention.objects.duplicates(
                        siret=request.POST.get("siret"),
                        nom=request.POST.get("nom") or "",
                        adresse=request.POST.get("adresse") or "",
                    )
                    .filter(pk=attach_to)
                    .first()
                )
            if lieu is None:
                raise Http404
            lieu.aidants.add(self.aidant)
            django_messages.success(
                request,
                f"Vous êtes désormais rattaché au lieu d’intervention « {lieu.nom} ».",
            )
            return redirect("espace_aidant:lieu_intervention_detail", pk=lieu.pk)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        data = dict(form.cleaned_data)
        siret_infos = data.pop("_siret_infos", None)
        duplicates = LieuIntervention.objects.duplicates(
            siret=data.get("siret"),
            nom=data.get("nom") or "",
            adresse=data.get("adresse") or "",
        ).prefetch_related("aidants")
        if duplicates.exists() and not self.request.POST.get("force_create"):
            # Re-display the form with the duplicates proposed for attachment
            context = self.get_context_data(form=form)
            context["duplicates"] = duplicates
            return self.render_to_response(context)
        lieu = LieuIntervention.objects.create(
            nom=data["nom"],
            siret=data.get("siret") or None,
            typologie=data["typologie"],
            adresse=data.get("adresse") or "",
            complement_adresse=data.get("complement_adresse") or "",
            est_itinerant=data.get("est_itinerant", False),
            visible_sur_cartographie=data.get("visible_sur_cartographie", False),
            # Structured address fields from SIRENE (when SIRET was used)
            adresse_voie=(siret_infos or {}).get("adresse_voie", ""),
            code_postal=(siret_infos or {}).get("code_postal", ""),
            commune=(siret_infos or {}).get("commune", ""),
            code_insee=(siret_infos or {}).get("code_insee", ""),
            latitude=(siret_infos or {}).get("latitude"),
            longitude=(siret_infos or {}).get("longitude"),
        )
        lieu.aidants.add(self.aidant)
        # If SIRENE provided coordinates, skip the BAN geocoding call.
        # Otherwise, geocode via BAN (which also fills structured fields).
        if not lieu.a_des_coordonnees:
            lieu.geolocaliser()
        django_messages.success(
            self.request,
            f"Le lieu d’intervention « {lieu.nom} » a été ajouté avec succès.",
        )
        return redirect("espace_aidant:lieu_intervention_detail", pk=lieu.pk)


@method_decorator(login_required, name="dispatch")
class LieuInterventionUpdateView(UpdateView):
    template_name = "aidants_connect_web/espace_aidant/lieux/form.html"
    form_class = LieuInterventionForm
    context_object_name = "lieu"

    def get_queryset(self):
        return LieuIntervention.objects.pour_aidant(self.request.user)

    def form_valid(self, form):
        siret_infos = form.cleaned_data.pop("_siret_infos", None)
        lieu = form.save()
        if siret_infos:
            # SIRET was used to auto-fill the address: apply the structured
            # SIRENE data directly.
            lieu.adresse_voie = siret_infos.get("adresse_voie", "")
            lieu.code_postal = siret_infos.get("code_postal", "")
            lieu.commune = siret_infos.get("commune", "")
            lieu.code_insee = siret_infos.get("code_insee", "")
            lieu.latitude = siret_infos.get("latitude")
            lieu.longitude = siret_infos.get("longitude")
            lieu.save(
                update_fields=(
                    "adresse_voie",
                    "code_postal",
                    "commune",
                    "code_insee",
                    "latitude",
                    "longitude",
                    "updated_at",
                )
            )
        elif not lieu.a_des_coordonnees:
            lieu.geolocaliser()
        django_messages.success(
            self.request,
            f"Le lieu d’intervention « {lieu.nom} » a été modifié avec succès.",
        )
        return redirect("espace_aidant:lieu_intervention_detail", pk=lieu.pk)


@method_decorator(login_required, name="dispatch")
class LieuInterventionDetailView(DetailView):
    template_name = "aidants_connect_web/espace_aidant/lieux/detail.html"
    context_object_name = "lieu"

    def get_queryset(self):
        return LieuIntervention.objects.pour_aidant(self.request.user)

    def get_context_data(self, **kwargs):
        kwargs["aidants_du_lieu"] = self.object.aidants.all().order_by(
            "last_name", "first_name"
        )
        return super().get_context_data(**kwargs)


@method_decorator(login_required, name="dispatch")
class LieuInterventionDeleteView(DeleteView):
    template_name = "aidants_connect_web/espace_aidant/lieux/confirm_delete.html"
    context_object_name = "lieu"
    success_url = reverse_lazy("espace_aidant:lieux_intervention")
    # DeletionMixin implements HTTP DELETE, which calls self.object.delete()
    # directly and would bypass form_valid() (and its shared-location guard).
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return LieuIntervention.objects.pour_aidant(self.request.user)

    def get_context_data(self, **kwargs):
        kwargs["autres_aidants_count"] = self.object.aidants.exclude(
            pk=self.request.user.pk
        ).count()
        return super().get_context_data(**kwargs)

    def form_valid(self, form):
        lieu = self.object
        nom = lieu.nom
        if lieu.aidants.exclude(pk=self.request.user.pk).exists():
            # Other aidants are still attached to this location: only remove
            # the current user's attachment, keep the location for the others.
            lieu.aidants.remove(self.request.user)
            django_messages.success(
                self.request,
                f"Vous n’êtes plus rattaché au lieu d’intervention « {nom} ». "
                "Le lieu reste accessible aux autres personnes qui y sont "
                "rattachées.",
            )
            return redirect(self.get_success_url())
        response = super().form_valid(form)
        django_messages.success(
            self.request,
            f"Le lieu d’intervention « {nom} » a été supprimé avec succès.",
        )
        return response
