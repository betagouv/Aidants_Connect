from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages as django_messages
from django.test import TestCase, tag
from django.test.client import Client
from django.urls import resolve, reverse

from django_otp.plugins.otp_totp.models import TOTPDevice

from aidants_connect_common.constants import JournalActionKeywords
from aidants_connect_web.models import Aidant, Journal
from aidants_connect_web.tests.factories import (
    AidantFactory,
    AutorisationFactory,
    MandatFactory,
    OrganisationFactory,
    UsagerFactory,
)
from aidants_connect_web.views import espace_aidant, usagers


@tag("usagers")
class EspaceAidantHomePageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()

    def test_anonymous_user_cannot_access_espace_aidant_view(self):
        response = self.client.get(reverse("espace_aidant:home"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?{urlencode({'next': reverse('espace_aidant:home')})}",
        )

    def test_espace_aidant_home_url_triggers_the_right_view(self):
        found = resolve(reverse("espace_aidant:home"))
        self.assertEqual(found.func.view_class, espace_aidant.Home)

    def test_espace_aidant_home_url_triggers_the_right_template(self):
        self.client.force_login(self.aidant)
        response = self.client.get(reverse("espace_aidant:home"))
        self.assertTemplateUsed(response, "aidants_connect_web/espace_aidant/home.html")

    def test_formation_attestation_tile_is_visible_for_aidant_with_mandat_rights(self):
        aidant_with_rights = AidantFactory(can_create_mandats=True)
        self.client.force_login(aidant_with_rights)
        response = self.client.get(reverse("espace_aidant:home"))
        self.assertContains(response, "Attestation de formation")

    def test_formation_attestation_tile_is_hidden_for_aidant_without_mandat_rights(
        self,
    ):
        aidant_without_rights = AidantFactory(can_create_mandats=False)
        self.client.force_login(aidant_without_rights)
        response = self.client.get(reverse("espace_aidant:home"))
        self.assertNotContains(response, "Attestation de formation")


@tag("aidants")
class BannerNotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.aidant_without_totp: Aidant = AidantFactory(
            username="aidant_without_totp",
            validated_cgu_version=settings.CGU_CURRENT_VERSION,
            post__is_organisation_manager=True,
        )

    def test_ask_to_activate_totp_device(self):
        self.assertFalse(self.aidant_without_totp.has_a_totp_device)
        self.client.force_login(self.aidant_without_totp)
        response = self.client.get(reverse("espace_aidant:home"))
        response_content = response.content.decode("utf-8")
        self.assertIn("/type-carte", response_content)


@tag("usagers")
class ValidateCGU(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Riri has never validated any CGU
        cls.aidant_riri: Aidant = AidantFactory(username="riri")
        # Fifi has validated previous a previous CGU version
        cls.aidant_fifi: Aidant = AidantFactory(
            username="fifi", validated_cgu_version="0.1"
        )
        # Loulou is up to date
        cls.aidant_loulou: Aidant = AidantFactory(
            username="loulou", validated_cgu_version=settings.CGU_CURRENT_VERSION
        )

    def test_triggers_correct_view(self):
        found = resolve(reverse("espace_aidant:cgu"))
        self.assertEqual(found.func.view_class, espace_aidant.ValidateCGU)

    def test_renders_correct_template(self):
        self.client.force_login(self.aidant_riri)
        response = self.client.get(reverse("espace_aidant:cgu"))
        self.assertTemplateUsed(
            response, "aidants_connect_web/espace_aidant/validate_cgu.html"
        )

    def test_must_accept_cgus(self):
        self.client.force_login(self.aidant_riri)
        response = self.client.post(reverse("espace_aidant:cgu"), {"agree": False})
        self.assertEqual(200, response.status_code)
        self.assertEqual(
            "Ce champ est obligatoire.",
            response.context_data["form"].errors["agree"][0],
        )

    def test_accepts_cgus(self):
        self.client.force_login(self.aidant_riri)
        self.assertIsNone(self.aidant_riri.validated_cgu_version)
        response = self.client.post(reverse("espace_aidant:cgu"), {"agree": True})
        self.assertIsNone(self.aidant_riri.validated_cgu_version)
        self.assertRedirects(response, reverse("espace_aidant:home"))

    def test_ask_to_validate_cgu_if_no_cgu_validated(self):
        self.client.force_login(self.aidant_riri)
        response = self.client.get(reverse("espace_aidant:home"))
        response_content = response.content.decode("utf-8")
        self.assertIn(
            "valider les conditions générales d’utilisation",
            response_content,
            "CGU message is hidden, it should be visible",
        )

    def test_ask_to_validate_cgu_if_obsolete_cgu_validated(self):
        self.client.force_login(self.aidant_fifi)
        response = self.client.get(reverse("espace_aidant:home"))
        response_content = response.content.decode("utf-8")
        self.assertIn(
            "valider les conditions générales d’utilisation",
            response_content,
            "CGU message is hidden, it should be visible",
        )

    def test_dont_ask_to_validate_cgu_if_no_need(self):
        self.client.force_login(self.aidant_loulou)
        response = self.client.get(reverse("espace_aidant:home"))
        response_content = response.content.decode("utf-8")
        self.assertNotIn(
            "valider les conditions générales d’utilisation",
            response_content,
            "CGU message is shown, it should be hidden",
        )


@tag("usagers")
class SwitchOrganisationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.home_url = reverse("espace_aidant:home")
        cls.aidant = AidantFactory()

        cls.first_org = OrganisationFactory(name="First")
        cls.second_org = OrganisationFactory(name="Second")
        cls.aidant_with_orgs = AidantFactory(organisation=cls.first_org)
        cls.aidant_with_orgs.organisations.set((cls.first_org, cls.second_org))
        cls.referent_with_orgs = AidantFactory(
            organisation=cls.first_org, can_create_mandats=False
        )

    def test_switch_url_triggers_the_right_view(self):
        found = resolve(reverse("espace_aidant:switch_main_organisation"))
        self.assertEqual(found.func.view_class, espace_aidant.SwitchMainOrganisation)

    def test_switch_url_triggers_http_method_not_allowed(self):
        self.client.force_login(self.aidant)
        response = self.client.get(reverse("espace_aidant:switch_main_organisation"))
        self.assertRedirects(response, reverse("espace_aidant:home"))

    def test_aidant_can_switch_to_an_org_they_belong_to(self):
        orgas = self.aidant_with_orgs.organisations.all()
        self.client.force_login(self.aidant_with_orgs)
        self.assertEqual(
            Journal.objects.filter(
                action=JournalActionKeywords.SWITCH_ORGANISATION
            ).count(),
            0,
        )
        response = self.client.post(
            reverse("espace_aidant:switch_main_organisation"),
            {"organisation": orgas[1].id},
        )
        self.assertRedirects(response, self.home_url, fetch_redirect_response=False)
        self.aidant_with_orgs.refresh_from_db()
        self.assertEqual(self.aidant_with_orgs.organisation.id, orgas[1].id)
        self.assertEqual(
            Journal.objects.filter(
                action=JournalActionKeywords.SWITCH_ORGANISATION
            ).count(),
            1,
        )

        # Same test for referent
        orgas = self.referent_with_orgs.organisations.all()
        self.client.force_login(self.referent_with_orgs)
        self.assertEqual(
            Journal.objects.filter(
                action=JournalActionKeywords.SWITCH_ORGANISATION
            ).count(),
            1,
        )
        response = self.client.post(
            reverse("espace_aidant:switch_main_organisation"),
            {"organisation": orgas[0].id},
        )
        self.assertRedirects(response, self.home_url, fetch_redirect_response=False)
        self.referent_with_orgs.refresh_from_db()
        self.assertEqual(self.referent_with_orgs.organisation.id, orgas[0].id)
        self.assertEqual(
            Journal.objects.filter(
                action=JournalActionKeywords.SWITCH_ORGANISATION
            ).count(),
            2,
        )

    def test_aidant_cannot_switch_to_an_unexisting_orga(self):
        # L'organisation initiale de l'aidant est first_org
        initial_org_id = self.aidant_with_orgs.organisation.id
        self.client.force_login(self.aidant_with_orgs)
        response = self.client.post(
            reverse("espace_aidant:switch_main_organisation"),
            {"organisation": 9876543},
        )
        self.assertRedirects(
            response,
            reverse("espace_aidant:home"),
            fetch_redirect_response=False,
        )
        response = self.client.get(reverse("espace_aidant:switch_main_organisation"))
        messages = list(django_messages.get_messages(response.wsgi_request))
        self.assertEqual(
            "Erreur : il est impossible de sélectionner cette organisation.",
            messages[0].message,
        )
        self.aidant_with_orgs.refresh_from_db()
        # Vérifier que l'organisation n'a pas changé
        self.assertEqual(self.aidant_with_orgs.organisation.id, initial_org_id)

    def test_aidant_cannot_switch_to_an_org_they_dont_belong(self):
        # L'organisation initiale de l'aidant est first_org
        initial_org_id = self.aidant_with_orgs.organisation.id
        unrelated_org = OrganisationFactory(name="Totally unrelated people")
        self.client.force_login(self.aidant_with_orgs)
        response = self.client.post(
            reverse("espace_aidant:switch_main_organisation"),
            {"organisation": unrelated_org.id},
        )
        self.assertRedirects(
            response,
            reverse("espace_aidant:home"),
            fetch_redirect_response=False,
        )
        messages = list(django_messages.get_messages(response.wsgi_request))
        self.assertEqual(
            "Erreur : il est impossible de sélectionner cette organisation.",
            messages[0].message,
        )
        self.aidant_with_orgs.refresh_from_db()
        # Vérifier que l'organisation n'a pas changé
        self.assertEqual(self.aidant_with_orgs.organisation.id, initial_org_id)

    def test_organisations_are_listed_in_alphabetical_order(self):
        zz_org = OrganisationFactory(name="ZZ Organisation")
        numeric_org = OrganisationFactory(name="12 Organisation commence par nombre")
        aa_org = OrganisationFactory(name="AA Organisation")
        aidant = AidantFactory(organisation=zz_org)
        aidant.organisations.set((zz_org, numeric_org, aa_org))

        self.client.force_login(aidant)
        response = self.client.get(self.home_url)
        content = response.content.decode("utf-8")
        menu = content[content.index("Mes organisations") :]

        positions = [menu.index(org.name) for org in (numeric_org, aa_org, zz_org)]
        self.assertEqual(positions, sorted(positions))


@tag("usagers")
class UsagersIndexPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()

    def test_usagers_index_url_triggers_the_usagers_index_view(self):
        found = resolve(reverse("espace_aidant:usagers"))
        self.assertEqual(found.func, usagers.usagers_index)

    def test_usagers_index_url_triggers_the_usagers_index_template(self):
        self.client.force_login(self.aidant)
        response = self.client.get(reverse("espace_aidant:usagers"))
        self.assertTemplateUsed(response, "aidants_connect_web/usagers/usagers.html")


@tag("usagers")
class UsagersDetailsPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory()
        cls.other_aidant = AidantFactory()
        cls.usager = UsagerFactory()
        cls.mandat = MandatFactory(
            organisation=cls.aidant.organisation, usager=cls.usager
        )
        AutorisationFactory(mandat=cls.mandat)

    def test_usager_details_url_triggers_the_usager_details_view(self):
        found = resolve(
            reverse(
                "espace_aidant:usager_details", kwargs={"usager_id": self.usager.id}
            )
        )
        self.assertIs(found.func.view_class, usagers.UsagerView)

    def test_usager_detail_isnt_visible_for_anonymous_user(self):
        usager_url = reverse(
            "espace_aidant:usager_details", kwargs={"usager_id": self.usager.id}
        )
        response = self.client.get(usager_url)
        str_redirect = f"{reverse('login')}?{urlencode({'next': usager_url})}"
        self.assertRedirects(response, str_redirect)

    def test_usager_details_isnt_visible_for_another_aidant(self):
        self.client.force_login(self.other_aidant)
        response = self.client.get(
            reverse(
                "espace_aidant:usager_details", kwargs={"usager_id": self.usager.id}
            )
        )
        self.assertTemplateNotUsed(response, "aidants_connect_web/usager-details.html")
        self.assertRedirects(response, reverse("espace_aidant:home"))

    def test_usager_details_url_triggers_the_usager_details_template(self):
        self.client.force_login(self.aidant)
        response = self.client.get(
            reverse(
                "espace_aidant:usager_details", kwargs={"usager_id": self.usager.id}
            )
        )
        self.assertTemplateUsed(response, "aidants_connect_web/usager-details.html")

    def test_usager_details_template_dynamic_title(self):
        self.client.force_login(self.aidant)
        response = self.client.get(
            reverse(
                "espace_aidant:usager_details", kwargs={"usager_id": self.usager.id}
            )
        )
        response_content = response.content.decode("utf-8")
        self.assertIn(
            "<title>Homer Simpson - Aidants Connect</title>", response_content
        )

    def test_usager_details_renew_mandat(self):
        self.client.force_login(self.aidant)
        response = self.client.get(
            reverse(
                "espace_aidant:usager_details", kwargs={"usager_id": self.usager.id}
            )
        )
        response_content = response.content.decode("utf-8")
        self.assertIn("Renouveler", response_content)
        self.assertIn(
            reverse("espace_aidant:renew_mandat", kwargs={"usager_id": self.usager.id}),
            response_content,
        )


@tag("aidants", "totp")
class LowerTOTPToleranceOnLoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = Client()
        cls.aidant = AidantFactory(username="tic")
        cls.other_aidant = AidantFactory(username="tac")

    def create_correct_device(self, aidant):
        correct_device = TOTPDevice(user=aidant, tolerance=0, confirmed=True)
        correct_device.save()

    def create_overtolerant_device(self, aidant):
        tolerant_device = TOTPDevice(user=aidant, tolerance=50, confirmed=True)
        tolerant_device.save()

    def count_overtolerant_devices(self):
        return TOTPDevice.objects.filter(tolerance__gt=1).count()

    def test_login_ok_with_one_overtolerant_device(self):
        self.create_overtolerant_device(self.aidant)
        self.assertEqual(1, self.count_overtolerant_devices())
        self.client.force_login(self.aidant)
        self.assertEqual(0, self.count_overtolerant_devices())

    def test_login_ok_with_several_overtolerant_devices(self):
        for _ in range(5):
            self.create_overtolerant_device(self.aidant)
        self.assertEqual(5, self.count_overtolerant_devices())
        self.client.force_login(self.aidant)
        self.assertEqual(0, self.count_overtolerant_devices())

    def test_login_ok_with_no_overtolerant_device(self):
        self.create_correct_device(self.aidant)
        self.client.force_login(self.aidant)
        self.assertEqual(0, self.count_overtolerant_devices())

    def test_no_other_users_device_is_changed(self):
        self.create_correct_device(self.aidant)
        self.create_overtolerant_device(self.other_aidant)
        self.assertEqual(1, self.count_overtolerant_devices())
        self.client.force_login(self.aidant)
        self.assertEqual(1, self.count_overtolerant_devices())
