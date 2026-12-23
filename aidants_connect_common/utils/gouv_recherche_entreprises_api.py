import logging
from typing import Optional

from django.conf import settings

import requests as python_request
from requests.exceptions import RequestException

logger = logging.getLogger()

# (connect, read) timeout in seconds for calls to the Recherche d'entreprises
# API, so a slow or unavailable remote service cannot hold a worker indefinitely.
API_TIMEOUT = (2, 5)


def _build_street_address(etablissement: dict) -> str:
    """
    Build the street-level address (numero + indice + type + libelle voie)
    from the structured SIRENE fields, aligned with the "adresse" field
    expected by the standard-mediation-num schema.
    """
    parts = [
        etablissement.get("numero_voie"),
        etablissement.get("indice_repetition"),
        etablissement.get("type_voie"),
        etablissement.get("libelle_voie"),
    ]
    return " ".join(str(p).strip() for p in parts if p and str(p).strip())


def infos_entreprise_depuis_siret(siret: str) -> Optional[dict]:
    """
    Query the public "Recherche d'entreprises" API (api.gouv.fr, no token
    required) to deduce the name and address of an establishment from its
    SIRET number.

    Doc: https://recherche-entreprises.api.gouv.fr/docs

    :return: a dict with `nom`, `adresse` (full formatted address), and
    structured address fields (`adresse_voie`, `code_postal`, `commune`,
    `code_insee`, `latitude`, `longitude`), or `None` if the call failed
    or no establishment matches the SIRET.
    """
    if settings.RECHERCHE_ENTREPRISES_API_DISABLED:
        return None

    try:
        response = python_request.get(
            settings.RECHERCHE_ENTREPRISES_API_BASE_URL,
            params={"q": siret, "page": 1, "per_page": 1},
            headers={"Accept": "application/json"},
            timeout=API_TIMEOUT,
        )
        response.raise_for_status()
        result = response.json()
    except RequestException as e:
        logger.warning(
            "Recherche d'entreprises API did not respond correctly", exc_info=e
        )
        return None

    results = result.get("results") or []
    if not results:
        return None

    unite_legale = results[0]
    etablissements = unite_legale.get("matching_etablissements") or []
    etablissement = next(
        (e for e in etablissements if e.get("siret") == siret),
        etablissements[0] if etablissements else (unite_legale.get("siege") or {}),
    )

    nom = unite_legale.get("nom_complet") or unite_legale.get("nom_raison_sociale")
    adresse = etablissement.get("adresse")
    if not nom and not adresse:
        return None

    latitude = etablissement.get("latitude")
    longitude = etablissement.get("longitude")

    return {
        "nom": nom,
        "adresse": adresse,
        "adresse_voie": _build_street_address(etablissement),
        "code_postal": etablissement.get("code_postal") or "",
        "commune": etablissement.get("libelle_commune") or "",
        "code_insee": etablissement.get("commune") or "",
        "latitude": float(latitude) if latitude else None,
        "longitude": float(longitude) if longitude else None,
    }
