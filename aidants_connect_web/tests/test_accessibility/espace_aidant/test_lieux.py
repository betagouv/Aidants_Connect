from django.urls import reverse

from aidants_connect_common.tests.test_accessibility.test_playwright import (
    AccessibilityTestCase,
    async_test,
)
from aidants_connect_web.tests.factories import AidantFactory, LieuInterventionFactory


class LieuInterventionDetailAccessibilityTests(AccessibilityTestCase):
    def setUp(self):
        super().setUp()
        self.aidant = AidantFactory(post__with_otp_device=True)
        self.otp_token = self.aidant.staticdevice_set.first().token_set.first().token
        self.lieu = LieuInterventionFactory(
            aidants=[self.aidant],
            latitude=48.8566,
            longitude=2.3522,
            visible_sur_cartographie=False,
        )

    async def _open_detail(self):
        await self.login_aidant(self.aidant, self.otp_token)
        await self.page.goto(
            self.live_server_url
            + reverse(
                "espace_aidant:lieu_intervention_detail", kwargs={"pk": self.lieu.pk}
            )
        )
        await self.page.wait_for_load_state("domcontentloaded")

    @async_test
    async def test_accessibility(self):
        await self.lazy_loading(self._open_detail)
        await self.check_accessibility(
            page_name="espace_aidant:lieu_intervention_detail", strict=True
        )


class LieuxInterventionListAccessibilityTests(AccessibilityTestCase):
    def setUp(self):
        super().setUp()
        self.aidant = AidantFactory(post__with_otp_device=True)
        self.otp_token = self.aidant.staticdevice_set.first().token_set.first().token
        LieuInterventionFactory(
            aidants=[self.aidant],
            latitude=48.8566,
            longitude=2.3522,
            visible_sur_cartographie=True,
        )

    async def _open_list(self):
        await self.login_aidant(self.aidant, self.otp_token)
        await self.page.goto(
            self.live_server_url + reverse("espace_aidant:lieux_intervention")
        )
        await self.page.wait_for_load_state("domcontentloaded")

    @async_test
    async def test_accessibility(self):
        await self.lazy_loading(self._open_list)
        await self.check_accessibility(
            page_name="espace_aidant:lieux_intervention", strict=True
        )


class LieuInterventionNewDuplicatesAccessibilityTests(AccessibilityTestCase):
    def setUp(self):
        super().setUp()
        self.aidant = AidantFactory(post__with_otp_device=True)
        self.otp_token = self.aidant.staticdevice_set.first().token_set.first().token
        LieuInterventionFactory(
            nom="Mairie de Houlbec",
            adresse="1 place de la Mairie, 27120 HOULBEC COCHEREL",
        )

    async def _submit_form_with_duplicate(self):
        await self.login_aidant(self.aidant, self.otp_token)
        await self.page.goto(
            self.live_server_url + reverse("espace_aidant:lieu_intervention_new")
        )
        # Duplicate based on name + address (without SIRET, therefore without a
        # call to the external API)
        await self.page.fill("#id_nom", "Mairie de Houlbec")
        # The typologie field is an autocomplete (autoComplete.js): type to
        # filter, wait for the suggestions, then select with the keyboard
        await self.page.fill("#id_typologie-autocomplete", "Bib")
        await self.page.wait_for_selector(".autocomplete-input_wrapper ul li")
        await self.page.press("#id_typologie-autocomplete", "ArrowDown")
        await self.page.press("#id_typologie-autocomplete", "Enter")
        await self.page.fill(
            "#id_adresse", "1 place de la Mairie, 27120 HOULBEC COCHEREL"
        )
        await self.page.click(".fr-btns-group button[type='submit']")
        await self.page.wait_for_load_state("domcontentloaded")

    @async_test
    async def test_accessibility(self):
        await self.lazy_loading(self._submit_form_with_duplicate)
        await self.check_accessibility(
            page_name="espace_aidant:lieu_intervention_new+duplicates", strict=True
        )


class LieuInterventionNewAccessibilityTests(AccessibilityTestCase):
    def setUp(self):
        super().setUp()
        self.aidant = AidantFactory(post__with_otp_device=True)
        self.otp_token = self.aidant.staticdevice_set.first().token_set.first().token

    async def _open_form(self):
        await self.login_aidant(self.aidant, self.otp_token)
        await self.page.goto(
            self.live_server_url + reverse("espace_aidant:lieu_intervention_new")
        )
        await self.page.wait_for_load_state("domcontentloaded")

    @async_test
    async def test_accessibility(self):
        await self.lazy_loading(self._open_form)
        await self.check_accessibility(
            page_name="espace_aidant:lieu_intervention_new", strict=True
        )
