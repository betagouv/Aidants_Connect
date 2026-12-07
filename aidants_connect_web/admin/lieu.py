from django.contrib import admin
from django.contrib.admin import ModelAdmin, register

from aidants_connect.admin import VisibleToAdminMetier, admin_site
from aidants_connect_web.models import LieuIntervention


class LieuInterventionAidantInline(admin.TabularInline):
    model = LieuIntervention.aidants.through
    extra = 0
    verbose_name = "Aidant rattaché"
    verbose_name_plural = "Aidants rattachés"


@register(LieuIntervention, site=admin_site)
class LieuInterventionAdmin(VisibleToAdminMetier, ModelAdmin):
    list_display = (
        "nom",
        "typologie",
        "siret",
        "display_adresse",
        "est_itinerant",
        "visible_sur_cartographie",
        "updated_at",
    )
    list_filter = ("typologie", "est_itinerant", "visible_sur_cartographie")
    search_fields = ("nom", "siret", "adresse")
    readonly_fields = ("created_at", "updated_at")
    inlines = (LieuInterventionAidantInline,)
