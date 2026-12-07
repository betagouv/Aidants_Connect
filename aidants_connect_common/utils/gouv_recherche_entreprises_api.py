import logging
from typing import Optional

from django.conf import settings

import requests as python_request
from requests.exceptions import RequestException

logger = logging.getLogger()


def infos_entreprise_depuis_siret(siret: str) -> Optional[dict]:
    """
    Query the public "Recherche d'entreprises" API (api.gouv.fr, no token
    required) to deduce the name and address of an establishment from its
    SIRET number.

    Doc: https://recherche-entreprises.api.gouv.fr/docs

    :return: a `{"nom": ..., "adresse": ...}` dict, or `None` if the call
    failed or no establishment matches the SIRET.
    """
    if settings.RECHERCHE_ENTREPRISES_API_DISABLED:
        return None

    try:
        result = python_request.get(
            settings.RECHERCHE_ENTREPRISES_API_BASE_URL,
            params={"q": siret, "page": 1, "per_page": 1},
            headers={"Accept": "application/json"},
        ).json()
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
    return {"nom": nom, "adresse": adresse}
