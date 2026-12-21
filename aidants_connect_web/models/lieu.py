from __future__ import annotations

from typing import Optional

from django.db import models
from django.db.models import Q, QuerySet


class LieuInterventionTypologie(models.TextChoices):
    """
    Typologies of digital inclusion spaces, aligned with those of the
    COOP Médiation numérique (package @gouvfr-anct/lieux-de-mediation-numerique) :
    https://github.com/inclusion-numerique/coop-mediation-numerique/blob/main/src/features/lieux-activite/ui/libelles-typologie.ts
    """

    ACI = "ACI", "Structures porteuses d’ateliers et chantiers d’insertion (ACI)"
    ACIPHC = (
        "ACIPHC",
        "SIAE — Atelier chantier d’insertion premières heures en chantier",
    )
    AFPA = (
        "AFPA",
        "Agence nationale pour la formation professionnelle des adultes (AFPA)",
    )
    AI = "AI", "Associations intermédiaires (AI)"
    ASE = "ASE", "Aide sociale à l’enfance (ASE)"
    ASSO = "ASSO", "Associations"
    ASSO_CHOMEUR = "ASSO_CHOMEUR", "Associations de chômeurs"
    AUTRE = "Autre", "Autre"
    AVIP = "AVIP", "Crèche à vocation d'insertion professionnelle"
    BIB = "BIB", "Bibliothèque / Médiathèque"
    CAARUD = (
        "CAARUD",
        "CAARUD - Centre d'accueil et d'accompagnement à la réduction de risques "
        "pour usagers de drogues",
    )
    CADA = "CADA", "Centres d’accueil de demandeurs d’asile (CADA)"
    CAF = "CAF", "Caisses d’allocation familiale (CAF)"
    CAP_EMPLOI = "CAP_EMPLOI", "Cap Emploi"
    CAVA = "CAVA", "Centres d’adaptation à la vie active (CAVA)"
    CC = "CC", "Communautés de Commune"
    CCAS = "CCAS", "Centres communaux d’action sociale (CCAS)"
    CCONS = "CCONS", "Chambres consulaires (CCI, CMA, CA)"
    CD = "CD", "Conseils Départementaux (CD)"
    CDAS = "CDAS", "Centre départemental d’action sociale (CDAS)"
    CFP = "CFP", "Centre des finances publiques (CFP)"
    CHRS = "CHRS", "Centres d’hébergement et de réinsertion sociale (CHRS)"
    CHU = "CHU", "Centres d’hébergement d’urgence (CHU)"
    CIAS = "CIAS", "Centres intercommunaux d’action sociale (CIAS)"
    CIDFF = (
        "CIDFF",
        "Centres d’information sur les droits des femmes et des familles (CIDFF)",
    )
    CITMET = "CITMET", "Cité des métiers"
    CMP = "CMP", "Centre Médico Psychologique (CMP)"
    CMS = "CMS", "Centre Médico Social (CMS)"
    CPAM = "CPAM", "Caisse primaire d’assurance maladie (CPAM)"
    CPH = "CPH", "Centres provisoires d’hébergement (CPH)"
    CS = "CS", "Centre social"
    CSAPA = (
        "CSAPA",
        "CSAPA - Centre de soins, d'accompagnement et de prévention en addictologie",
    )
    CSC = "CSC", "Centre socioculturel (CSC)"
    DEETS = (
        "DEETS",
        "Directions de l’Economie, de l’Emploi, du Travail et des Solidarités (DEETS)",
    )
    DEPT = "DEPT", "Services sociaux du Conseil départemental"
    DIPLP = (
        "DIPLP",
        "Délégation interministérielle à la prévention et à la lutte "
        "contre la pauvreté",
    )
    E2C = "E2C", "E2C - École de la deuxième chance"
    EA = "EA", "Entreprise adaptée (EA)"
    EATT = "EATT", "Entreprise Adaptée (EATT)"
    EI = "EI", "Entreprises d’insertion (EI)"
    EITI = "EITI", "Entreprises d’insertion par le travail indépendant (EITI)"
    ENM = "ENM", "Espace Numérique Mobile (ENM)"
    EPCI = "EPCI", "Intercommunalité (EPCI)"
    EPI = "EPI", "Espace Public Internet (EPI)"
    EPIDE = "EPIDE", "EPIDE - Établissement pour l'insertion dans l'emploi"
    EPN = "EPN", "Espace publique numérique (EPN)"
    ES = "ES", "Épicerie solidaire (ES)"
    ESAT = "ESAT", "Établissements ou services d’aide par le travail (ESAT)"
    ESS = "ESS", "Entreprise de l'Économie Sociale et Solidaire"
    ETTI = "ETTI", "Entreprises de travail temporaire d’insertion (ETTI)"
    EVS = "EVS", "Espace de vie sociale (EVS)"
    FABLAB = "FABLAB", "Fablab"
    FABRIQUE = "FABRIQUE", "Fabrique"
    FAIS = "FAIS", "Fédérations d’acteurs de l’insertion et de la solidarité"
    FT = "FT", "France travail"
    GEIQ = (
        "GEIQ",
        "Groupements d’employeurs pour l’insertion et la qualification (GEIQ)",
    )
    HUDA = "HUDA", "Hébergement d'urgence pour demandeurs d'asile (HUDA)"
    LA_POSTE = "LA_POSTE", "La Poste"
    MDE = "MDE", "Maison de l'emploi"
    MDH = "MDH", "Maison des Habitants"
    MDEF = "MDEF", "Maison de l'emploi et de la formation"
    MDPH = "MDPH", "Maison Départementale des Personnes Handicapées"
    MDS = "MDS", "Maison Départementale des Solidarités"
    MJC = "MJC", "Maison des jeunes et de la culture"
    ML = "ML", "Mission Locale"
    MQ = "MQ", "Maison de quartier"
    MSA = "MSA", "Mutualité Sociale Agricole"
    MSAP = "MSAP", "Maison de Services Au Public (MSAP)"
    MUNI = "MUNI", "Municipalités"
    OACAS = (
        "OACAS",
        "Structures agréées Organisme d’accueil communautaire et d’activité "
        "solidaire (OACAS)",
    )
    ODC = "ODC", "Organisation délégataire d'un CD"
    OF = "OF", "Organisme de formations"
    OIL = "OIL", "Opérateur d'intermédiation locative"
    OPCS = "OPCS", "Organisation porteuse de la clause sociale"
    PAD = "PAD", "Point d'Accès au Droit"
    PENSION = "PENSION", "Pension de famille / résidence accueil"
    PI = "PI", "Point information"
    PIJ_BIJ = "PIJ_BIJ", "Points et bureaux information jeunesse (PIJ/BIJ)"
    PIMMS = "PIMMS", "Point Information Médiation Multi Services (PIMMS)"
    PJJ = "PJJ", "Protection judiciaire de la jeunesse (PJJ)"
    PLIE = "PLIE", "Plans locaux pour l’insertion et l’emploi (PLIE)"
    PREF = "PREF", "Préfecture, Sous-Préfecture"
    PREVENTION = "PREVENTION", "Service ou club de prévention"
    REG = "REG", "Région"
    RELAIS_LECTURE = "RELAIS_LECTURE", "Relais lecture"
    RESSOURCERIE = "RESSOURCERIE", "Ressourcerie"
    RFS = "RFS", "Réseau France Services"
    RS_FJT = "RS_FJT", "Résidence sociale / FJT - Foyer de Jeunes Travailleurs"
    SCP = "SCP", "Services et clubs de prévention"
    SPIP = "SPIP", "Services pénitentiaires d’insertion et de probation (SPIP)"
    TIERS_LIEUX = "TIERS_LIEUX", "Tiers lieu & coworking"
    UDAF = "UDAF", "Union Départementale d’Aide aux Familles (UDAF)"


def infos_depuis_siret(siret: str) -> Optional[dict]:
    """
    Deduce the name and postal address of an establishment from its SIRET
    number, via the public "Recherche d'entreprises" API (api.gouv.fr,
    no token required).

    :return: a `{"nom": ..., "adresse": ...}` dict, or `None` if the call
    did not succeed.
    """
    from aidants_connect_common.utils.gouv_recherche_entreprises_api import (
        infos_entreprise_depuis_siret,
    )

    return infos_entreprise_depuis_siret(siret)


def adresse_depuis_siret(siret: str) -> Optional[str]:
    """
    Deduce the postal address of an establishment from its SIRET number,
    via the public "Recherche d'entreprises" API.

    :return: the formatted address, or `None` if it could not be deduced.
    """
    infos = infos_depuis_siret(siret)
    return infos["adresse"] if infos else None


class LieuInterventionQuerySet(models.QuerySet):
    def pour_aidant(self, aidant) -> QuerySet:
        return self.filter(aidants=aidant)

    def duplicates(self, siret: Optional[str], nom: str, adresse: str) -> QuerySet:
        """
        :return: locations already on record that match the entered location —
         prioritizing matches via the SIRET, or otherwise via the address
         alone; when no address is provided (e.g. itinerant location), via
         the combination of name and address.
        """
        if siret:
            return self.filter(siret=siret)
        adresse = (adresse or "").strip()
        if adresse:
            return self.filter(adresse__iexact=adresse)
        return self.filter(Q(nom__iexact=nom.strip()) & Q(adresse__iexact=adresse))


class LieuIntervention(models.Model):
    nom = models.CharField("Nom du lieu d’intervention", max_length=255)
    siret = models.CharField(
        "N° SIRET", max_length=14, null=True, blank=True, db_index=True
    )
    typologie = models.CharField(
        "Typologie du lieu",
        max_length=32,
        choices=LieuInterventionTypologie.choices,
    )
    adresse = models.TextField("Adresse", blank=True, default="")
    complement_adresse = models.CharField(
        "Complément d’adresse", max_length=255, blank=True, default=""
    )
    # Structured address fields, aligned with the standard-mediation-num
    # schema (https://github.com/LaMednum/standard-mediation-num) for
    # export to the national cartography of digital inclusion locations.
    adresse_voie = models.CharField(
        "Voie (numéro, type et libellé)", max_length=255, blank=True, default=""
    )
    code_postal = models.CharField("Code postal", max_length=5, blank=True, default="")
    commune = models.CharField("Commune", max_length=100, blank=True, default="")
    code_insee = models.CharField(
        "Code INSEE de la commune", max_length=5, blank=True, default=""
    )
    est_itinerant = models.BooleanField("Lieu itinérant", default=False)
    visible_sur_cartographie = models.BooleanField(
        "Visible sur la cartographie nationale des lieux d’inclusion numérique",
        default=False,
    )
    latitude = models.FloatField("Latitude", null=True, blank=True)
    longitude = models.FloatField("Longitude", null=True, blank=True)

    created_at = models.DateTimeField("Date de création", auto_now_add=True)
    updated_at = models.DateTimeField("Date de modification", auto_now=True)

    objects = LieuInterventionQuerySet.as_manager()

    class Meta:
        verbose_name = "Lieu d’intervention"
        verbose_name_plural = "Lieux d’intervention"

    def __str__(self):
        return f"{self.nom} ({self.display_adresse})"

    @property
    def display_adresse(self) -> str:
        if self.est_itinerant:
            return "Lieu itinérant"
        adresse = self.adresse or "Adresse non renseignée"
        if self.complement_adresse:
            adresse = f"{adresse}, {self.complement_adresse}"
        return adresse

    @property
    def a_des_coordonnees(self) -> bool:
        return self.latitude is not None and self.longitude is not None

    @property
    def static_map_url(self) -> Optional[str]:
        """URL of a 600x400 static map image (WMS GetMap) centered on the location."""
        return self._static_map_url(600, 400)

    @property
    def static_map_url_small(self) -> Optional[str]:
        """URL of a 400x267 static map image, for small displays (side column)."""
        return self._static_map_url(400, 267)

    def _static_map_url(self, width: int, height: int) -> Optional[str]:
        """
        URL for a static map image (WMS GetMap) centered on the location,
        for display without JavaScript. `None` if the location is not geolocated.
        """
        if not self.a_des_coordonnees:
            return None
        import math
        from urllib.parse import urlencode

        from django.conf import settings

        # resolution of approximately 0.6 m/px (equivalent to zoom level 18)
        # at this scale the IGN Plan v2 is rendered as flat 2D vector data,
        # without hill shading
        resolution_mpx = 0.6  # meters per pixel
        metres_par_deg_lat = 111_320
        metres_par_deg_lon = 111_320 * math.cos(math.radians(self.latitude))
        largeur_deg = width * resolution_mpx / max(metres_par_deg_lon, 1)
        hauteur_deg = height * resolution_mpx / metres_par_deg_lat
        # CRS:84 : the order of the axes is (longitude, latitude)
        bbox = ",".join(
            f"{v:.6f}"
            for v in (
                self.longitude - largeur_deg / 2,
                self.latitude - hauteur_deg / 2,
                self.longitude + largeur_deg / 2,
                self.latitude + hauteur_deg / 2,
            )
        )
        params = {
            "SERVICE": "WMS",
            "VERSION": "1.3.0",
            "REQUEST": "GetMap",
            "LAYERS": "GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2",
            "STYLES": "",
            "CRS": "CRS:84",
            "BBOX": bbox,
            "WIDTH": str(width),
            "HEIGHT": str(height),
            "FORMAT": "image/png",
        }
        return f"{settings.STATIC_MAP_API_BASE_URL}?{urlencode(params)}"

    def geolocaliser(self) -> bool:
        """
        Geocode the location's address via the government's address API
        and stores the GPS coordinates along with the structured address
        fields (voie, code postal, commune, code INSEE).

        :return: True if the contact details have been updated.
        """
        if self.est_itinerant or not self.adresse:
            if self.latitude is not None or self.longitude is not None:
                self.latitude = None
                self.longitude = None
                self.save(update_fields=("latitude", "longitude", "updated_at"))
            return False
        from aidants_connect_common.utils.gouv_address_api import (
            geocode_adresse_complete,
        )

        resultat = geocode_adresse_complete(self.adresse)
        if resultat is None:
            return False
        self.latitude = resultat["latitude"]
        self.longitude = resultat["longitude"]
        self.adresse_voie = resultat["adresse_voie"]
        self.code_postal = resultat["code_postal"]
        self.commune = resultat["commune"]
        self.code_insee = resultat["code_insee"]
        self.save(
            update_fields=(
                "latitude",
                "longitude",
                "adresse_voie",
                "code_postal",
                "commune",
                "code_insee",
                "updated_at",
            )
        )
        return True
