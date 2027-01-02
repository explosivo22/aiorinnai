"""Every field of every model refuses a value of the wrong kind (story 47).

Walks the models' fields by their annotated types, so a new field, or a new
model added to `VALID`, is covered without a hand-written test. mashumaro
alone coerces quietly (``bool("false")``, ``int(1.7)``, a string iterated
into a tuple); this proves the models do not.
"""

from __future__ import annotations

import dataclasses
import inspect
import types
import typing

import pytest
from mashumaro import DataClassDictMixin

from aiorinnai import RinnaiApiError, TimeWindow, console, models
from aiorinnai.models import parse
from tests.fixtures import console_reply, console_sysinfo, fixture

if typing.TYPE_CHECKING:
    from aiorinnai.transport import JSONObject


def _device() -> JSONObject:
    record: JSONObject = fixture("GetDevice")["data"]["getDevice"]
    return record


# A valid payload for each model; a new model must be added here.
VALID: dict[type[DataClassDictMixin], JSONObject] = {
    models.Account: fixture("GetUserByEmail")["data"]["getUserByEmail"]["items"][0],
    models.WaterHeater: {**_device(), "module": fixture("shadow_serial")},
    models.WaterHeaterInfo: _device()["info"],
    models.WaterHeaterShadow: _device()["shadow"],
    models.ModuleStatus: fixture("shadow_serial"),
    models.RecirculationSchedule: _device()["schedule"]["items"][0],
    models.AlertHistoryEntry: fixture("ErrorByDate")["data"]["errorByDate"]["items"][0],
    models.LocalWaterHeater: dict(
        console.properties(console_reply("list").decode().splitlines())
    ),
    models.LocalSystemInfo: console_sysinfo(),
}

# A model whose fields are read from an object under one key of its payload.
WRAPPED: dict[type[DataClassDictMixin], str] = {models.LocalSystemInfo: "sysinfo"}

# A model read from one flat payload into other models: walk theirs instead.
FLAT: dict[type[DataClassDictMixin], tuple[type[DataClassDictMixin], ...]] = {
    models.LocalWaterHeater: (models.WaterHeaterInfo, models.WaterHeaterShadow),
}

# Values of the wrong kind for each kind of field.
WRONG: dict[str, list[object]] = {
    "int": ["12.5", 12.5, "twelve", True, [12]],
    "bool": ["true", "false", 1, 0, [True]],
    "str": [5, True, ["text"], {"text": 1}],
    "tuple": ["EndUser", {"EndUser": 1}, [5], [None], 7],
    "model": [[], "text", 5],
    "window": ["{start=06:00,end=08:00}", ["06:00"], [5], [None], 7],
}


def _kind(annotation: object) -> str:
    """Name the kind of a field's type, with ``| None`` taken off."""
    if isinstance(annotation, types.UnionType):
        (annotation,) = (arg for arg in annotation.__args__ if arg is not type(None))
    if annotation is TimeWindow:
        return "window"
    if typing.get_origin(annotation) is tuple:
        return "tuple"
    if isinstance(annotation, type) and issubclass(annotation, DataClassDictMixin):
        return "model"
    assert annotation in {int, bool, str}, f"no wrong values for {annotation}"
    return typing.cast("type", annotation).__name__


def _cases() -> list[tuple[type[DataClassDictMixin], str, object]]:
    cases = []
    for model in VALID:
        kinds: dict[str, str] = {}  # by key: a key two flat models share is one
        for walked in FLAT.get(model, (model,)):
            hints = typing.get_type_hints(walked)
            for model_field in dataclasses.fields(walked):  # type: ignore[arg-type]  # every key is a dataclass
                if model_field.name != "raw":
                    key = model_field.metadata.get("alias", model_field.name)
                    kinds[key] = _kind(hints[model_field.name])
        cases += [
            (model, key, wrong) for key, kind in kinds.items() for wrong in WRONG[kind]
        ]
    return cases


@pytest.mark.parametrize(
    ("model", "key", "wrong"),
    _cases(),
    ids=lambda value: value.__name__ if isinstance(value, type) else repr(value),
)
def test_a_value_of_the_wrong_kind_is_an_api_error(
    model: type[DataClassDictMixin], key: str, wrong: object
) -> None:
    payload = dict(VALID[model])
    if wrapper := WRAPPED.get(model):
        inner = payload[wrapper]
        assert isinstance(inner, dict)
        payload[wrapper] = {**inner, key: wrong}
    else:
        payload[key] = wrong

    with pytest.raises(RinnaiApiError):
        parse(model, payload, "a test payload")


@pytest.mark.parametrize("model", list(VALID), ids=lambda model: model.__name__)
def test_each_valid_payload_parses(model: type[DataClassDictMixin]) -> None:
    parse(model, VALID[model], "a test payload")


def test_every_model_is_walked_and_reads_strictly() -> None:
    defined = {
        value
        for value in vars(models).values()
        if inspect.isclass(value)
        and issubclass(value, DataClassDictMixin)
        and value not in {DataClassDictMixin, models._Model}
    }

    assert defined == set(VALID)
    for model in defined:
        assert issubclass(model, models._Model), f"{model.__name__} is not strict"
