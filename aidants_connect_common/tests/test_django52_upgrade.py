import re
from io import StringIO
from pathlib import Path

import django
from django import forms
from django.conf import settings
from django.core.management import call_command
from django.db import models
from django.test import SimpleTestCase, TestCase, tag

import pgtrigger

import aidants_connect.settings as project_settings
from aidants_connect.admin import admin_cdd_site, admin_of_site, admin_site
from aidants_connect_common.constants import (
    ChoicesEnum,
    ChoicesMeta,
    DictChoices,
    TextChoicesEnum,
)
from aidants_connect_common.forms import PatchedErrorList
from aidants_connect_common.models import Commune, Department
from aidants_connect_common.utils import PGTriggerExtendedFunc
from aidants_connect_common.widgets import DetailedChoices

PROJECT_APPS = (
    "aidants_connect",
    "aidants_connect_common",
    "aidants_connect_erp",
    "aidants_connect_habilitation",
    "aidants_connect_overrides",
    "aidants_connect_pico_cms",
    "aidants_connect_web",
)


def project_python_files(include_tests=False, include_migrations=False):
    for app in PROJECT_APPS:
        for path in (Path(settings.BASE_DIR) / app).rglob("*.py"):
            parts = path.parts
            if not include_migrations and "migrations" in parts:
                continue
            if not include_tests and "tests" in parts:
                continue
            yield path


@tag("django52")
class Django52UpgradeTests(SimpleTestCase):
    def test_installed_django_version_is_5_2(self):
        self.assertEqual(django.VERSION[:2], (5, 2))

    def test_project_settings_do_not_define_removed_use_l10n(self):
        self.assertFalse(hasattr(project_settings, "USE_L10N"))

    def test_choices_meta_extends_django_choices_type(self):
        from django.db.models.enums import ChoicesType

        self.assertTrue(issubclass(ChoicesMeta, ChoicesType))

    def test_check_constraints_do_not_use_deprecated_check_keyword(self):
        # Migrations incluses : Django 6.0 ne saura plus les charger avec check=.
        pattern = re.compile(r"(?:^|CheckConstraint\()\s*check=", re.MULTILINE)
        offenders = [
            str(path)
            for path in project_python_files(include_migrations=True)
            if "CheckConstraint(" in (text := path.read_text()) and pattern.search(text)
        ]
        self.assertEqual(offenders, [])

    def test_code_does_not_use_removed_django_timezone_utc(self):
        pattern = re.compile(r"(?<![\w.])timezone\.utc")
        offenders = [
            str(path)
            for path in project_python_files(include_tests=True)
            if "from django.utils import timezone\n" in (text := path.read_text())
            and pattern.search(text)
        ]
        self.assertEqual(offenders, [])

    def test_model_save_overrides_do_not_pass_positional_arguments(self):
        # Arguments positionnels de Model.save() : dépréciés en 5.1, retirés en 6.0.
        pattern = re.compile(r"super\(\)\.a?save\(\s*+(?![*)]|\w+=)")
        offenders = [
            str(path)
            for path in project_python_files()
            if ("models" in path.parts or path.name == "models.py")
            and pattern.search(path.read_text())
        ]
        self.assertEqual(offenders, [])

    def test_admin_url_fields_set_assume_scheme(self):
        # Sans assume_scheme, forms.URLField émet un RemovedInDjango60Warning.
        # Seuls les sites branchés dans les URLs (admin.site de dsfr ne l'est pas).
        offenders = [
            f"{site.name}:{model._meta.label}.{field.name}"
            for site in (admin_site, admin_of_site, admin_cdd_site)
            for model, model_admin in site._registry.items()
            for field in model._meta.fields
            if isinstance(field, models.URLField)
            and model_admin.formfield_for_dbfield(field, request=None).assume_scheme
            != "https"
        ]
        self.assertEqual(offenders, [])


class ExampleDictChoices(DictChoices):
    SMS = {"label": "Par SMS"}

    @staticmethod
    def _human_readable_name(enum_item):
        return enum_item.label["label"]


class ExampleChoicesEnum(ChoicesEnum):
    SMS = "Par SMS"


class ExampleTextChoicesEnum(TextChoicesEnum):
    SMS = "Par SMS"


@tag("django52")
class ChoicesStrTests(SimpleTestCase):
    def test_dict_choices_str_returns_value(self):
        self.assertEqual(str(ExampleDictChoices.SMS), "SMS")

    def test_choices_enum_str_returns_value(self):
        self.assertEqual(str(ExampleChoicesEnum.SMS), "SMS")

    def test_text_choices_enum_str_returns_value(self):
        self.assertEqual(str(ExampleTextChoicesEnum.SMS), "SMS")

    def test_char_field_saves_dict_choices_value(self):
        field = models.CharField(choices=ExampleDictChoices.model_choices)
        self.assertEqual(field.get_prep_value(ExampleDictChoices.SMS), "SMS")


@tag("django52")
class PatchedErrorListTests(SimpleTestCase):
    def test_patched_error_list_accepts_field_id_from_django_5_2(self):
        errors = PatchedErrorList(["erreur"], field_id="id_champ")
        self.assertEqual(errors.field_id, "id_champ")


@tag("django52")
class DetailedChoicesTests(SimpleTestCase):
    def field(self):
        return forms.ChoiceField(
            choices=DetailedChoices([("papiers", {"titre": "Papiers"})])
        )

    def test_choice_field_keeps_dict_labels_with_detailed_choices(self):
        self.assertEqual(
            list(self.field().choices), [("papiers", {"titre": "Papiers"})]
        )

    def test_choice_field_accepts_key_of_dict_label_with_detailed_choices(self):
        self.assertEqual(self.field().clean("papiers"), "papiers")


@tag("django52")
class PGTriggerExtendedFuncTests(SimpleTestCase):
    def render(self, func):
        trigger = pgtrigger.Trigger(
            name="test", when=pgtrigger.Before, operation=pgtrigger.Insert, func=func
        )
        return func.render(**trigger.get_func_template_kwargs(Commune))

    def test_render_uses_trigger_model_template_kwargs(self):
        func = PGTriggerExtendedFunc("{meta.db_table}.{columns.name}")
        self.assertEqual(self.render(func), f"{Commune._meta.db_table}.name")

    def test_render_adds_additionnal_models_template_kwargs(self):
        func = PGTriggerExtendedFunc(
            "{Department_meta.db_table}.{Department_columns.name}",
            additionnal_models={"Department": Department},
        )
        self.assertEqual(self.render(func), f"{Department._meta.db_table}.name")


@tag("django52")
class Django52MigrationsTests(TestCase):
    def test_models_have_no_missing_migrations(self):
        out = StringIO()
        try:
            call_command(
                "makemigrations", "--check", "--dry-run", stdout=out, stderr=out
            )
        except SystemExit:
            self.fail(f"Migrations manquantes :\n{out.getvalue()}")
