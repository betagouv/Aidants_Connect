from unittest.mock import patch

from django.test import TestCase, override_settings

from requests.exceptions import HTTPError, RequestException

from aidants_connect_common.utils import gouv_recherche_entreprises_api as api
from aidants_connect_common.utils.gouv_recherche_entreprises_api import (
    infos_entreprise_depuis_siret,
)

API_URL = "https://recherche-entreprises.api.gouv.fr/search"

SIRET = "35600034100018"

REPONSE = {
    "results": [
        {
            "siren": "356000000",
            "nom_complet": "LA POSTE",
            "nom_raison_sociale": "LA POSTE",
            "siege": {"siret": "35600034100018", "adresse": "ADRESSE DU SIEGE"},
            "matching_etablissements": [
                {
                    "siret": SIRET,
                    "adresse": "9 RUE DU COLONEL PIERRE AVIA 75015 PARIS",
                    "numero_voie": "9",
                    "indice_repetition": None,
                    "type_voie": "RUE",
                    "libelle_voie": "DU COLONEL PIERRE AVIA",
                    "code_postal": "75015",
                    "libelle_commune": "PARIS",
                    "commune": "75115",
                    "latitude": "48.8322",
                    "longitude": "2.2856",
                }
            ],
        }
    ]
}


@override_settings(
    RECHERCHE_ENTREPRISES_API_DISABLED=False,
    RECHERCHE_ENTREPRISES_API_BASE_URL=API_URL,
)
class InfosEntrepriseDepuisSiretTests(TestCase):
    def test_api_disabled_returns_none(self):
        with override_settings(RECHERCHE_ENTREPRISES_API_DISABLED=True):
            self.assertIsNone(infos_entreprise_depuis_siret(SIRET))

    @patch.object(api.python_request, "get")
    def test_returns_nom_and_adresse_of_matching_etablissement(self, mock_get):
        mock_get.return_value.json.return_value = REPONSE
        infos = infos_entreprise_depuis_siret(SIRET)
        self.assertEqual(
            infos,
            {
                "nom": "LA POSTE",
                "adresse": "9 RUE DU COLONEL PIERRE AVIA 75015 PARIS",
                "adresse_voie": "9 RUE DU COLONEL PIERRE AVIA",
                "code_postal": "75015",
                "commune": "PARIS",
                "code_insee": "75115",
                "latitude": 48.8322,
                "longitude": 2.2856,
            },
        )
        mock_get.assert_called_once_with(
            API_URL,
            params={"q": SIRET, "page": 1, "per_page": 1},
            headers={"Accept": "application/json"},
            timeout=api.API_TIMEOUT,
        )

    @patch.object(api.python_request, "get")
    def test_falls_back_to_siege_when_no_matching_etablissement(self, mock_get):
        reponse = {
            "results": [{**REPONSE["results"][0], "matching_etablissements": []}]
        }
        mock_get.return_value.json.return_value = reponse
        infos = infos_entreprise_depuis_siret(SIRET)
        self.assertEqual(infos["adresse"], "ADRESSE DU SIEGE")

    @patch.object(api.python_request, "get")
    def test_no_result_returns_none(self, mock_get):
        mock_get.return_value.json.return_value = {"results": []}
        self.assertIsNone(infos_entreprise_depuis_siret(SIRET))

    @patch.object(api.python_request, "get")
    def test_request_error_returns_none(self, mock_get):
        mock_get.side_effect = RequestException("boom")
        self.assertIsNone(infos_entreprise_depuis_siret(SIRET))

    @patch.object(api.python_request, "get")
    def test_http_error_returns_none(self, mock_get):
        mock_get.return_value.raise_for_status.side_effect = HTTPError("boom")
        self.assertIsNone(infos_entreprise_depuis_siret(SIRET))

    @patch.object(api.python_request, "get")
    def test_timeout_is_passed_to_request(self, mock_get):
        mock_get.return_value.json.return_value = REPONSE
        infos_entreprise_depuis_siret(SIRET)
        self.assertEqual(mock_get.call_args.kwargs["timeout"], api.API_TIMEOUT)
