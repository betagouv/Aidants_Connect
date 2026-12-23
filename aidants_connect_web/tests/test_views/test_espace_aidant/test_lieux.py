import re
from unittest.mock import patch
from urllib.parse import urlencode

from django.test import TestCase, tag
from django.test.client import Client
from django.urls import resolve, reverse

from aidants_connect_web.models import LieuIntervention
from aidants_connect_web.tests.factories import AidantFactory, LieuInterventionFactory
from aidants_connect_web.views import lieux as lieux_views

LIEU_DATA = {
    "siret": "",
    "nom": "Médiathèque de Houlbec",
    "typologie": "BIB",
    "adresse": "45 avenue du Général de Gaulle, 27120 HOULBEC COCHEREL",
    "complement_adresse": "",
    "visible_sur_cartographie": "on",
}


@tag("lieux")
class LieuxInterventionListViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()
        cls.url = reverse("espace_aidant:lieux_intervention")

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            f"{reverse('login')}?{urlencode({'next': self.url})}",
        )

    def test_url_triggers_the_right_view(self):
        found = resolve(self.url)
        self.assertEqual(found.func.view_class, lieux_views.LieuxInterventionListView)

    def test_url_triggers_the_right_template(self):
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertTemplateUsed(
            response, "aidants_connect_web/espace_aidant/lieux/list.html"
        )

    def test_list_shows_only_lieux_attached_to_the_aidant(self):
        mon_lieu = LieuInterventionFactory(aidants=[self.aidant], nom="Mon lieu")
        autre_lieu = LieuInterventionFactory(nom="Lieu autre aidant")
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertContains(response, mon_lieu.nom)
        self.assertContains(response, "Ménilles")
        self.assertNotContains(response, autre_lieu.nom)

    def test_add_button_is_centered_in_empty_message_when_list_is_empty(self):
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertContains(response, "Ajouter un lieu")
        self.assertContains(response, reverse("espace_aidant:lieu_intervention_new"))
        self.assertContains(response, 'id="add_lieu_intervention_empty"')
        self.assertNotContains(response, 'id="add_lieu_intervention"')
        # The empty state is a blue-background panel, not an alert.
        self.assertContains(response, "lieux-vide")
        self.assertContains(response, "css/lieux-intervention.css")
        self.assertNotContains(response, "fr-alert--info")

    def test_add_button_is_in_header_when_lieux_exist(self):
        LieuInterventionFactory(aidants=[self.aidant])
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertContains(response, 'id="add_lieu_intervention"')
        self.assertNotContains(response, 'id="add_lieu_intervention_empty"')

    def test_home_page_shows_lieux_tile_with_counter(self):
        LieuInterventionFactory.create_batch(2, aidants=[self.aidant])
        self.client.force_login(self.aidant)
        response = self.client.get(reverse("espace_aidant:home"))
        self.assertContains(response, "Lieux d’intervention")
        self.assertContains(response, "2 lieux")
        self.assertContains(response, reverse("espace_aidant:lieux_intervention"))

    def test_home_page_shows_empty_counter(self):
        self.client.force_login(self.aidant)
        response = self.client.get(reverse("espace_aidant:home"))
        self.assertContains(response, "Aucun lieu renseigné")

    def test_default_view_is_grille_with_cards(self):
        LieuInterventionFactory(
            aidants=[self.aidant], latitude=48.8566, longitude=2.3522
        )
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertNotContains(response, "fr-table")
        self.assertContains(response, "lieu-tuile-carte")
        self.assertContains(response, "Mes lieux d’intervention")

    def test_vue_param_is_ignored_and_grille_is_always_shown(self):
        LieuInterventionFactory(
            aidants=[self.aidant], latitude=48.8566, longitude=2.3522
        )
        self.client.force_login(self.aidant)
        response = self.client.get(self.url + "?vue=liste")
        self.assertNotContains(response, "fr-table")
        self.assertContains(response, "lieu-tuile-carte")

    def test_list_shows_cards_with_small_map_and_aidants_count(self):
        lieu = LieuInterventionFactory(
            aidants=[self.aidant],
            nom="Lieu en grille",
            latitude=48.8566,
            longitude=2.3522,
            visible_sur_cartographie=False,
        )
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertNotContains(response, "fr-table")
        self.assertContains(response, "lieu-tuile-carte")
        self.assertContains(response, "WIDTH=400")
        self.assertContains(response, "Lieu en grille")
        self.assertContains(response, "Mis à jour le")
        self.assertContains(response, "Non visible sur la cartographie")
        self.assertContains(response, "1 aidant")
        self.assertContains(response, "Supprimer")
        self.assertContains(
            response,
            reverse("espace_aidant:lieu_intervention_delete", kwargs={"pk": lieu.pk}),
        )

    def test_list_shows_visible_badge_when_on_cartographie(self):
        LieuInterventionFactory(
            aidants=[self.aidant, AidantFactory(), AidantFactory()],
            visible_sur_cartographie=True,
        )
        LieuInterventionFactory.create_batch(2, aidants=[self.aidant])
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertContains(response, "Visible sur la cartographie")
        self.assertContains(response, "3 aidants")
        self.assertContains(response, "3 LIEUX D’INTERVENTION")


@tag("lieux")
class LieuInterventionCreateViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()
        cls.url = reverse("espace_aidant:lieu_intervention_new")

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            f"{reverse('login')}?{urlencode({'next': self.url})}",
        )

    def test_url_triggers_the_right_view(self):
        found = resolve(self.url)
        self.assertEqual(found.func.view_class, lieux_views.LieuInterventionCreateView)

    def test_get_renders_the_form_template(self):
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertTemplateUsed(
            response, "aidants_connect_web/espace_aidant/lieux/form.html"
        )
        self.assertContains(response, "cartographie nationale")
        self.assertContains(
            response, "Rendre ce lieu d’intervention visible sur la cartographie"
        )
        # Mise en page façon maquette : fil d'Ariane, carte « Identification du lieu »
        self.assertContains(response, "Mes lieux d’intervention")
        self.assertContains(response, "Identification du lieu")
        self.assertContains(
            response, "Sauf mention contraire, tous les champs sont obligatoires."
        )
        self.assertContains(response, "N° SIRET à 14 chiffres")
        # Pas d'astérisque dans les labels (convention du projet)
        labels = re.findall(
            r"<label[^>]*>(.*?)</label>", response.content.decode(), re.S
        )
        self.assertTrue(labels)
        self.assertTrue(all("*" not in label for label in labels))
        self.assertContains(
            response, reverse("espace_aidant:lieu_intervention_siret_lookup")
        )

    def test_post_valid_data_creates_lieu_and_redirects_to_detail(self):
        self.client.force_login(self.aidant)
        response = self.client.post(self.url, LIEU_DATA)
        lieu = LieuIntervention.objects.get(nom=LIEU_DATA["nom"])
        self.assertRedirects(
            response,
            reverse("espace_aidant:lieu_intervention_detail", kwargs={"pk": lieu.pk}),
        )
        self.assertTrue(lieu.visible_sur_cartographie)
        self.assertIn(self.aidant, lieu.aidants.all())

    def test_post_without_adresse_and_not_itinerant_fails(self):
        self.client.force_login(self.aidant)
        data = {**LIEU_DATA, "adresse": ""}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(LieuIntervention.objects.exists())
        self.assertContains(response, "l’adresse est obligatoire")

    def test_post_itinerant_lieu_without_adresse_is_valid(self):
        self.client.force_login(self.aidant)
        data = {**LIEU_DATA, "adresse": "", "est_itinerant": "on"}
        response = self.client.post(self.url, data)
        lieu = LieuIntervention.objects.get(nom=LIEU_DATA["nom"])
        self.assertRedirects(
            response,
            reverse("espace_aidant:lieu_intervention_detail", kwargs={"pk": lieu.pk}),
        )
        self.assertTrue(lieu.est_itinerant)
        self.assertEqual(lieu.adresse, "")

    def test_post_with_invalid_siret_fails(self):
        self.client.force_login(self.aidant)
        data = {**LIEU_DATA, "siret": "123"}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(LieuIntervention.objects.exists())
        self.assertContains(response, "14 chiffres")

    @patch("aidants_connect_web.forms.infos_depuis_siret")
    def test_siret_deduces_adresse_automatically(self, mock_infos):
        mock_infos.return_value = {
            "nom": "Mairie de Paris",
            "adresse": "1 rue de la République, 75001 PARIS",
            "adresse_voie": "1 RUE DE LA REPUBLIQUE",
            "code_postal": "75001",
            "commune": "PARIS",
            "code_insee": "75101",
            "latitude": 48.8566,
            "longitude": 2.3522,
        }
        self.client.force_login(self.aidant)
        data = {**LIEU_DATA, "siret": "78866504300012", "adresse": ""}
        response = self.client.post(self.url, data)
        lieu = LieuIntervention.objects.get(siret="78866504300012")
        self.assertRedirects(
            response,
            reverse("espace_aidant:lieu_intervention_detail", kwargs={"pk": lieu.pk}),
        )
        mock_infos.assert_called_once_with("78866504300012")
        self.assertEqual(lieu.adresse, "1 rue de la République, 75001 PARIS")
        self.assertEqual(lieu.adresse_voie, "1 RUE DE LA REPUBLIQUE")
        self.assertEqual(lieu.code_postal, "75001")
        self.assertEqual(lieu.commune, "PARIS")
        self.assertEqual(lieu.code_insee, "75101")
        self.assertEqual(lieu.latitude, 48.8566)
        self.assertEqual(lieu.longitude, 2.3522)


@tag("lieux")
class LieuInterventionDuplicatesInFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()
        cls.autre_aidant = AidantFactory()
        cls.lieu_existant = LieuInterventionFactory(
            nom="Mairie de Houlbec",
            siret="78866504300012",
            adresse="1 place de la Mairie, 27120 HOULBEC COCHEREL",
            aidants=[cls.autre_aidant],
        )
        cls.url = reverse("espace_aidant:lieu_intervention_new")

    def _duplicate_data(self):
        # Duplicate detected by name + address (no SIRET, no external API call)
        return {
            **LIEU_DATA,
            "siret": "",
            "nom": "Mairie de Houlbec",
            "adresse": "1 place de la Mairie, 27120 HOULBEC COCHEREL",
        }

    def test_post_with_duplicate_shows_duplicates_in_form_without_creating(self):
        self.client.force_login(self.aidant)
        response = self.client.post(self.url, self._duplicate_data())
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "aidants_connect_web/espace_aidant/lieux/form.html"
        )
        self.assertContains(response, 'id="duplicates-alert"')
        self.assertContains(
            response, 'class="fr-callout fr-mt-4v" id="duplicates-alert"'
        )
        self.assertContains(response, "1 lieu déjà déclaré à cette adresse")
        self.assertContains(response, self.lieu_existant.nom)
        self.assertContains(response, "J’interviens ici")
        self.assertContains(response, 'name="attach_to"')
        self.assertContains(response, "Créer ce lieu quand même")
        # No new location created at this stage
        self.assertEqual(LieuIntervention.objects.count(), 1)

    def test_post_with_same_adresse_but_different_nom_shows_duplicates(self):
        """Duplicate detection is based solely on the address (excluding SIRET),
        even if the name entered is different."""
        self.client.force_login(self.aidant)
        data = {**self._duplicate_data(), "nom": "Autre nom pour le même lieu"}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="duplicates-alert"')
        self.assertContains(response, self.lieu_existant.nom)
        self.assertEqual(LieuIntervention.objects.count(), 1)

    def test_post_with_same_adresse_different_case_shows_duplicates(self):
        self.client.force_login(self.aidant)
        data = {
            **self._duplicate_data(),
            "adresse": "1 PLACE DE LA MAIRIE, 27120 houlbec cocherel",
        }
        response = self.client.post(self.url, data)
        self.assertContains(response, 'id="duplicates-alert"')
        self.assertEqual(LieuIntervention.objects.count(), 1)

    def test_post_with_different_adresse_and_same_name_creates_location(self):
        """An identical name at a different address is not a duplicate."""
        self.client.force_login(self.aidant)
        data = {
            **self._duplicate_data(),
            "adresse": "12 rue des Lilas, 75020 PARIS",
        }
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(LieuIntervention.objects.count(), 2)

    def test_attach_to_existing_location_via_form_button(self):
        self.client.force_login(self.aidant)
        response = self.client.post(
            self.url,
            {**self._duplicate_data(), "attach_to": str(self.lieu_existant.pk)},
        )
        self.assertRedirects(
            response,
            reverse(
                "espace_aidant:lieu_intervention_detail",
                kwargs={"pk": self.lieu_existant.pk},
            ),
        )
        self.assertIn(self.aidant, self.lieu_existant.aidants.all())
        # Always just one location in the database
        self.assertEqual(LieuIntervention.objects.count(), 1)

    def test_force_create_creates_location_despite_duplicates(self):
        self.client.force_login(self.aidant)
        response = self.client.post(
            self.url, {**self._duplicate_data(), "force_create": "1"}
        )
        self.assertEqual(LieuIntervention.objects.count(), 2)
        nouveau = LieuIntervention.objects.exclude(pk=self.lieu_existant.pk).get()
        self.assertRedirects(
            response,
            reverse(
                "espace_aidant:lieu_intervention_detail", kwargs={"pk": nouveau.pk}
            ),
        )
        self.assertIn(self.aidant, nouveau.aidants.all())

    def test_cannot_attach_to_a_location_that_is_not_a_duplicate(self):
        autre_lieu = LieuInterventionFactory(siret="00000000000000")
        self.client.force_login(self.aidant)
        response = self.client.post(
            self.url,
            {**self._duplicate_data(), "attach_to": str(autre_lieu.pk)},
        )
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(self.aidant, autre_lieu.aidants.all())

    def test_attach_to_with_invalid_pk_is_404(self):
        self.client.force_login(self.aidant)
        response = self.client.post(
            self.url, {**self._duplicate_data(), "attach_to": "abc"}
        )
        self.assertEqual(response.status_code, 404)

    def test_attach_from_siret_card_works_with_incomplete_form(self):
        """The "J’interviens ici" button on the SIRET card creates an association
        even if the rest of the form is not filled out (intercepted
        before validation)."""
        self.client.force_login(self.aidant)
        response = self.client.post(
            self.url,
            {
                "siret": self.lieu_existant.siret,
                "attach_to": str(self.lieu_existant.pk),
            },
        )
        self.assertRedirects(
            response,
            reverse(
                "espace_aidant:lieu_intervention_detail",
                kwargs={"pk": self.lieu_existant.pk},
            ),
        )
        self.assertIn(self.aidant, self.lieu_existant.aidants.all())
        self.assertEqual(LieuIntervention.objects.count(), 1)

    def test_attach_to_with_mismatched_siret_is_404(self):
        self.client.force_login(self.aidant)
        response = self.client.post(
            self.url,
            {"siret": "00000000000000", "attach_to": str(self.lieu_existant.pk)},
        )
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(self.aidant, self.lieu_existant.aidants.all())


@tag("lieux")
class LieuInterventionDetailViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()
        cls.lieu = LieuInterventionFactory(
            aidants=[cls.aidant], latitude=48.8566, longitude=2.3522
        )
        cls.url = reverse(
            "espace_aidant:lieu_intervention_detail", kwargs={"pk": cls.lieu.pk}
        )

    def test_url_triggers_the_right_view(self):
        found = resolve(self.url)
        self.assertEqual(found.func.view_class, lieux_views.LieuInterventionDetailView)

    def test_attached_aidant_can_see_detail_with_static_map(self):
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertTemplateUsed(
            response, "aidants_connect_web/espace_aidant/lieux/detail.html"
        )
        self.assertContains(response, self.lieu.nom)
        self.assertContains(response, self.lieu.siret)
        # Carte statique WMS (image + pointeur CSS), sans JS
        self.assertContains(response, "data.geopf.fr/wms-r?")
        self.assertContains(response, "REQUEST=GetMap")
        # CRS:84 -> BBOX en (longitude, latitude)
        self.assertContains(response, "CRS=CRS%3A84")
        self.assertContains(response, "lieu-carte__pin")
        self.assertNotContains(response, "leaflet")
        # La carte affichée dans la colonne de droite est en petit format
        self.assertContains(response, "WIDTH=400")
        self.assertContains(response, "HEIGHT=267")

    def test_detail_without_coordinates_does_not_show_map(self):
        lieu = LieuInterventionFactory(
            aidants=[self.aidant], latitude=None, longitude=None
        )
        self.client.force_login(self.aidant)
        response = self.client.get(
            reverse("espace_aidant:lieu_intervention_detail", kwargs={"pk": lieu.pk})
        )
        self.assertNotContains(response, "data.geopf.fr")
        self.assertNotContains(response, "lieu-carte__pin")
        self.assertIsNone(lieu.static_map_url)

    def test_itinerant_lieu_shows_itinerant_badge(self):
        lieu = LieuInterventionFactory(
            aidants=[self.aidant], est_itinerant=True, adresse=""
        )
        self.client.force_login(self.aidant)
        response = self.client.get(
            reverse("espace_aidant:lieu_intervention_detail", kwargs={"pk": lieu.pk})
        )
        self.assertContains(response, "Lieu itinérant")

    def test_detail_shows_cartographie_callout_and_toggle_when_not_visible(self):
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertContains(response, "cartographie-callout")
        self.assertContains(response, "toggle-cartographie")
        self.assertContains(
            response,
            reverse(
                "espace_aidant:lieu_intervention_toggle_cartographie",
                kwargs={"pk": self.lieu.pk},
            ),
        )

    def test_detail_hides_cartographie_callout_when_visible(self):
        self.lieu.visible_sur_cartographie = True
        self.lieu.save()
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertNotContains(response, "cartographie-callout")
        self.assertContains(response, "toggle-cartographie")
        self.assertContains(response, "Visible sur la cartographie nationale")

    def test_other_aidant_gets_404(self):
        autre_aidant = AidantFactory()
        self.client.force_login(autre_aidant)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            f"{reverse('login')}?{urlencode({'next': self.url})}",
        )


@tag("lieux")
class LieuInterventionToggleCartographieTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()
        cls.lieu = LieuInterventionFactory(
            aidants=[cls.aidant], visible_sur_cartographie=False
        )
        cls.url = reverse(
            "espace_aidant:lieu_intervention_toggle_cartographie",
            kwargs={"pk": cls.lieu.pk},
        )
        cls.detail_url = reverse(
            "espace_aidant:lieu_intervention_detail", kwargs={"pk": cls.lieu.pk}
        )

    def test_url_triggers_the_right_view(self):
        found = resolve(self.url)
        self.assertEqual(found.func, lieux_views.lieu_intervention_toggle_cartographie)

    def test_post_toggles_visibility_on_and_redirects_to_detail(self):
        self.client.force_login(self.aidant)
        response = self.client.post(self.url)
        self.assertRedirects(response, self.detail_url)
        self.lieu.refresh_from_db()
        self.assertTrue(self.lieu.visible_sur_cartographie)

    def test_post_toggles_visibility_off(self):
        self.lieu.visible_sur_cartographie = True
        self.lieu.save()
        self.client.force_login(self.aidant)
        response = self.client.post(self.url)
        self.assertRedirects(response, self.detail_url)
        self.lieu.refresh_from_db()
        self.assertFalse(self.lieu.visible_sur_cartographie)

    def test_get_is_not_allowed(self):
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 405)
        self.lieu.refresh_from_db()
        self.assertFalse(self.lieu.visible_sur_cartographie)

    def test_other_aidant_gets_404(self):
        autre_aidant = AidantFactory()
        self.client.force_login(autre_aidant)
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 404)
        self.lieu.refresh_from_db()
        self.assertFalse(self.lieu.visible_sur_cartographie)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.post(self.url)
        self.assertRedirects(
            response,
            f"{reverse('login')}?{urlencode({'next': self.url})}",
        )


@tag("lieux")
class LieuInterventionDeleteViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()
        cls.lieu = LieuInterventionFactory(aidants=[cls.aidant])
        cls.url = reverse(
            "espace_aidant:lieu_intervention_delete", kwargs={"pk": cls.lieu.pk}
        )

    def test_url_triggers_the_right_view(self):
        found = resolve(self.url)
        self.assertEqual(found.func.view_class, lieux_views.LieuInterventionDeleteView)

    def test_get_shows_confirmation_page(self):
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertTemplateUsed(
            response, "aidants_connect_web/espace_aidant/lieux/confirm_delete.html"
        )
        self.assertContains(response, self.lieu.nom)

    def test_post_deletes_lieu_and_redirects_to_list(self):
        self.client.force_login(self.aidant)
        response = self.client.post(self.url)
        self.assertRedirects(response, reverse("espace_aidant:lieux_intervention"))
        self.assertFalse(LieuIntervention.objects.filter(pk=self.lieu.pk).exists())

    def test_post_with_other_aidants_only_removes_current_user_attachment(self):
        autre_aidant = AidantFactory()
        self.lieu.aidants.add(autre_aidant)
        self.client.force_login(self.aidant)
        response = self.client.post(self.url)
        self.assertRedirects(response, reverse("espace_aidant:lieux_intervention"))
        self.assertTrue(LieuIntervention.objects.filter(pk=self.lieu.pk).exists())
        self.assertFalse(self.lieu.aidants.filter(pk=self.aidant.pk).exists())
        self.assertTrue(self.lieu.aidants.filter(pk=autre_aidant.pk).exists())

    def test_get_with_other_aidants_shows_detachment_wording(self):
        self.lieu.aidants.add(AidantFactory())
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertContains(response, "Confirmer mon retrait")
        self.assertNotContains(response, "Cette action est définitive")

    def test_get_without_other_aidants_shows_deletion_wording(self):
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertContains(response, "Confirmer la suppression")
        self.assertContains(response, "Cette action est définitive")

    def test_other_aidant_gets_404(self):
        autre_aidant = AidantFactory()
        self.client.force_login(autre_aidant)
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 404)
        self.assertTrue(LieuIntervention.objects.filter(pk=self.lieu.pk).exists())

    def test_delete_method_is_not_allowed(self):
        autre_aidant = AidantFactory()
        self.lieu.aidants.add(autre_aidant)
        self.client.force_login(self.aidant)

        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, 405)
        self.assertTrue(LieuIntervention.objects.filter(pk=self.lieu.pk).exists())
        self.assertEqual(self.lieu.aidants.count(), 2)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            f"{reverse('login')}?{urlencode({'next': self.url})}",
        )


@tag("lieux")
class LieuInterventionUpdateViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()
        cls.lieu = LieuInterventionFactory(aidants=[cls.aidant], nom="Ancien nom")
        cls.url = reverse(
            "espace_aidant:lieu_intervention_edit", kwargs={"pk": cls.lieu.pk}
        )

    def test_url_triggers_the_right_view(self):
        found = resolve(self.url)
        self.assertEqual(found.func.view_class, lieux_views.LieuInterventionUpdateView)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            f"{reverse('login')}?{urlencode({'next': self.url})}",
        )

    def test_get_renders_prefilled_form(self):
        self.client.force_login(self.aidant)
        response = self.client.get(self.url)
        self.assertTemplateUsed(
            response, "aidants_connect_web/espace_aidant/lieux/form.html"
        )
        self.assertContains(response, "Modifier le lieu d’intervention")
        self.assertContains(response, "Ancien nom")
        self.assertContains(response, "Enregistrer les modifications")

    def test_list_links_to_detail_and_detail_has_an_edit_button(self):
        self.client.force_login(self.aidant)
        response = self.client.get(reverse("espace_aidant:lieux_intervention"))
        self.assertContains(
            response,
            reverse(
                "espace_aidant:lieu_intervention_detail", kwargs={"pk": self.lieu.pk}
            ),
        )
        response = self.client.get(
            reverse(
                "espace_aidant:lieu_intervention_detail", kwargs={"pk": self.lieu.pk}
            )
        )
        self.assertContains(response, self.url)
        self.assertContains(response, "Modifier")

    def test_post_updates_location_and_redirects_to_detail(self):
        self.client.force_login(self.aidant)
        data = {
            **LIEU_DATA,
            "nom": "Nouveau nom",
            "adresse": "10 rue des Lilas, 75020 PARIS",
        }
        response = self.client.post(self.url, data)
        self.assertRedirects(
            response,
            reverse(
                "espace_aidant:lieu_intervention_detail", kwargs={"pk": self.lieu.pk}
            ),
        )
        self.lieu.refresh_from_db()
        self.assertEqual(self.lieu.nom, "Nouveau nom")
        self.assertEqual(self.lieu.adresse, "10 rue des Lilas, 75020 PARIS")

    def test_post_can_clear_siret(self):
        self.client.force_login(self.aidant)
        data = {**LIEU_DATA, "siret": ""}
        self.client.post(self.url, data)
        self.lieu.refresh_from_db()
        self.assertIsNone(self.lieu.siret)

    def test_post_can_make_location_itinerant_and_clears_adresse(self):
        self.client.force_login(self.aidant)
        data = {**LIEU_DATA, "est_itinerant": "on"}
        self.client.post(self.url, data)
        self.lieu.refresh_from_db()
        self.assertTrue(self.lieu.est_itinerant)
        self.assertEqual(self.lieu.adresse, "")

    def test_post_without_adresse_and_not_itinerant_fails(self):
        self.client.force_login(self.aidant)
        data = {**LIEU_DATA, "adresse": "", "siret": ""}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.lieu.refresh_from_db()
        self.assertNotEqual(self.lieu.adresse, "")

    def test_other_aidant_gets_404(self):
        autre_aidant = AidantFactory()
        self.client.force_login(autre_aidant)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)
        response = self.client.post(self.url, LIEU_DATA)
        self.assertEqual(response.status_code, 404)
        self.lieu.refresh_from_db()
        self.assertEqual(self.lieu.nom, "Ancien nom")


@tag("lieux")
class LieuInterventionSiretLookupTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()
        cls.url = reverse("espace_aidant:lieu_intervention_siret_lookup")

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url, {"siret": "78866504300012"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_invalid_siret_returns_400(self):
        self.client.force_login(self.aidant)
        response = self.client.get(self.url, {"siret": "123"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("14 chiffres", response.json()["error"])

    @patch("aidants_connect_web.views.lieux.infos_depuis_siret")
    def test_valid_siret_returns_name_and_adresse(self, mock_infos):
        mock_infos.return_value = {
            "nom": "MAIRIE DE HOULBEC",
            "adresse": "1 place de la Mairie, 27120 HOULBEC COCHEREL",
        }
        self.client.force_login(self.aidant)
        response = self.client.get(self.url, {"siret": "78866504300012"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["nom"], "MAIRIE DE HOULBEC")
        self.assertEqual(
            data["adresse"], "1 place de la Mairie, 27120 HOULBEC COCHEREL"
        )
        mock_infos.assert_called_once_with("78866504300012")

    @patch("aidants_connect_web.views.lieux.infos_depuis_siret")
    def test_unknown_siret_returns_404(self, mock_infos):
        mock_infos.return_value = None
        self.client.force_login(self.aidant)
        response = self.client.get(self.url, {"siret": "78866504300012"})
        self.assertEqual(response.status_code, 404)
        self.assertIn("error", response.json())

    @patch("aidants_connect_web.views.lieux.infos_depuis_siret")
    def test_siret_of_existing_location_returns_exists_location(self, mock_infos):
        mock_infos.return_value = {
            "nom": "MAIRIE DE HOULBEC",
            "adresse": "1 place de la Mairie, 27120 HOULBEC COCHEREL",
        }
        lieu = LieuInterventionFactory(siret="78866504300012", aidants=[self.aidant])
        self.client.force_login(self.aidant)
        response = self.client.get(self.url, {"siret": "78866504300012"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["lieu_existant"]["id"], lieu.pk)
        self.assertEqual(data["lieu_existant"]["nom"], lieu.nom)
        self.assertEqual(data["lieu_existant"]["aidants_count"], 1)

    @patch("aidants_connect_web.views.lieux.infos_depuis_siret")
    def test_siret_without_existing_location_has_no_exists_location(self, mock_infos):
        mock_infos.return_value = {
            "nom": "MAIRIE DE HOULBEC",
            "adresse": "1 place de la Mairie, 27120 HOULBEC COCHEREL",
        }
        self.client.force_login(self.aidant)
        response = self.client.get(self.url, {"siret": "78866504300012"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("lieu_existant", response.json())


@tag("lieux")
class LieuInterventionSiretLookupApiTests(TestCase):
    """Le lookup SIRET s'appuie sur l'API publique Recherche d'entreprises."""

    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()
        cls.url = reverse("espace_aidant:lieu_intervention_siret_lookup")

    @patch(
        "aidants_connect_common.utils.gouv_recherche_entreprises_api"
        ".infos_entreprise_depuis_siret"
    )
    def test_uses_public_recherche_entreprises_api(self, mock_infos):
        mock_infos.return_value = {
            "nom": "LA POSTE",
            "adresse": "9 RUE DU COLONEL PIERRE AVIA 75015 PARIS",
        }
        self.client.force_login(self.aidant)
        response = self.client.get(self.url, {"siret": "35600034100018"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["nom"], "LA POSTE")
        self.assertEqual(
            response.json()["adresse"], "9 RUE DU COLONEL PIERRE AVIA 75015 PARIS"
        )
        mock_infos.assert_called_once_with("35600034100018")
