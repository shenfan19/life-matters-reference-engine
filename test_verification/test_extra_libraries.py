"""Extra model libraries mounted beside the primary one (ADR 0183).

Each test builds a primary and an extra library in a temporary folder, so the result does not depend on the
LM_MODELS_EXTRA of the machine.
"""

import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reference_engine.src.reference_engine import ReferenceEngine  # noqa: E402
from reference_engine.src.libraries import (  # noqa: E402
    ExtraLibrary, parse_extra_libraries, check_mounts, resolve_key, key_of)

BASE = '''
metadata:
  name: {name}
variables:
  {var}:
    type: parameter
    value: 1
'''

USER = '''
metadata:
  name: {name}
imports:
  - {imp}
variables:
  y:
    type: parameter
    value: 2
'''


def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text), encoding='utf-8')


@pytest.fixture
def libs(tmp_path):
    primary = tmp_path / 'primary' / 'models'
    extra = tmp_path / 'extra' / 'models'
    _write(primary / 'references' / 'base.yaml', BASE.format(name='base', var='x'))
    _write(extra / 'plans' / 'own.yaml', BASE.format(name='own', var='z'))
    _write(extra / 'plans' / 'uses_primary.yaml', USER.format(name='uses_primary', imp='references/base'))
    _write(extra / 'plans' / 'uses_own.yaml', USER.format(name='uses_own', imp='/plans/own'))
    _write(extra / 'plans' / 'uses_mount.yaml', USER.format(name='uses_mount', imp='draft/plans/own'))
    _write(primary / 'papers' / 'uses_draft.yaml', USER.format(name='uses_draft', imp='draft/plans/own'))
    return primary, (ExtraLibrary('draft', str(extra)),)


def _engine(libs):
    primary, extras = libs
    return ReferenceEngine(models_directory=str(primary), extra_libraries=extras)


def test_parse_names_and_default_name(tmp_path):
    libs = parse_extra_libraries('draft=C:/a/models; D:/b/more_models', tmp_path)
    assert [(lib.name, Path(lib.root)) for lib in libs] == [('draft', Path('C:/a/models')), ('more_models', Path('D:/b/more_models'))]
    with pytest.raises(ValueError):
        parse_extra_libraries('a=x;a=y', tmp_path)


def test_mount_name_may_not_shadow_a_primary_folder(libs):
    primary, extras = libs
    (primary / 'draft').mkdir()
    with pytest.raises(ValueError):
        check_mounts(str(primary), extras)


def test_keys_resolve_into_the_mounted_library(libs):
    primary, extras = libs
    target = resolve_key('draft/plans/own.yaml', str(primary), extras)
    assert Path(target) == Path(extras[0].root) / 'plans' / 'own.yaml'
    assert key_of(target, str(primary), extras) == 'draft/plans/own.yaml'
    with pytest.raises(ValueError):
        resolve_key('draft/../../primary/models/references/base.yaml', str(primary), extras)


def test_extra_model_loads_by_mounted_path_and_imports_the_primary_library(libs):
    engine = _engine(libs)
    assert engine.load_models(['draft/plans/uses_primary']), engine.loader.last_error
    assert set(engine.current_model.variables) == {'x', 'y'}


def test_rooted_import_looks_in_its_own_library_first(libs):
    engine = _engine(libs)
    assert engine.load_models(['draft/plans/uses_own']), engine.loader.last_error
    assert set(engine.current_model.variables) == {'z', 'y'}
    assert engine.load_models(['draft/plans/uses_mount']), engine.loader.last_error
    assert set(engine.current_model.variables) == {'z', 'y'}


def test_primary_model_cannot_import_an_extra_library(libs):
    engine = _engine(libs)
    assert not engine.load_models(['papers/uses_draft'])
    assert 'extra library' in engine.loader.last_error


def test_a_composition_may_name_extra_members(libs):
    engine = _engine(libs)
    data = {'metadata': {'name': 'composition'}, 'imports': ['references/base', 'draft/plans/own']}
    assert engine.load_model_data(data, 'composition'), engine.loader.last_error
    assert set(engine.current_model.variables) == {'x', 'z'}


def test_engine_without_extras_is_unchanged(libs):
    primary, _ = libs
    engine = ReferenceEngine(models_directory=str(primary))
    assert engine.load_models(['references/base']), engine.loader.last_error
    assert not engine.load_models(['draft/plans/own'])
