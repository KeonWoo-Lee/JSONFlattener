import pytest
from pydantic import ValidationError

from jsonparser.analyzer import inspect_records
from jsonparser.engine import extract_rows
from jsonparser.errors import ParserError
from jsonparser.models import Column, Plan
from jsonparser.paths import resolve, segments
from jsonparser.planner import make_plan


def test_pointer_decoding_and_array_index():
    assert resolve({"a/b": {"~": [5]}}, segments("/a~1b/~0/0")) == 5
    assert resolve({"": 9}, segments("/")) == 9
    assert resolve({"x": 1}, segments("")) == {"x": 1}


@pytest.mark.parametrize("path", ["a/b", "/a~", "/a~2b"])
def test_bad_pointers(path):
    with pytest.raises(ParserError):
        segments(path)


def test_full_discovery_finds_late_keys_and_separates_null_from_absent():
    records = [{"a": None}, {}, {"late": "서울", "a": "x"}]
    full = inspect_records(records)
    fields = {f["path"]: f for f in full["fields"]}
    assert not full["sample_only"]
    assert fields["/a"]["records_present"] == 2
    assert fields["/a"]["null_values"] == 1
    assert fields["/a"]["types"] == ["null", "string"]
    assert fields["/late"]["max_utf8_bytes"] == 6
    sampled = inspect_records(records, 1)
    assert sampled["sample_only"]
    assert "/late" not in [f["path"] for f in sampled["fields"]]


def test_array_observations_count_records_separately_from_values():
    schema = inspect_records([{"items": [{"sku": "A"}, {"sku": "B"}]}])
    field = next(f for f in schema["fields"] if f["path"] == "/items/sku")
    assert field["values_seen"] == 2
    assert field["records_present"] == 1
    assert field["through_array"]


def test_object_selection_expands_only_selected_fields():
    records = [{"id": 1, "customer": {"name": "Kim", "city": "Seoul"}, "secret": "omit"}]
    plan = make_plan(inspect_records(records), ["/id", "/customer"])
    assert [c.path for c in plan.columns] == ["/id", "/customer/name", "/customer/city"]
    assert list(extract_rows(records, plan)) == [
        {"id": 1, "customer_name": "Kim", "customer_city": "Seoul"}
    ]


def test_selection_overlap_and_name_collision():
    schema = inspect_records([{"a": {"b": 1}, "a_b": 2}])
    plan = make_plan(schema, ["/a", "/a/b", "/a_b"])
    assert [c.name for c in plan.columns] == ["a_b", "a_b_2"]


def test_unusual_key_names_keep_paths_and_receive_valid_column_names():
    records = [{"a\nb": 1, "a_b": 2, "": 3, "a/b": 4, "~": 5}]
    plan = make_plan(inspect_records(records), [""])
    assert len(plan.columns) == 5
    assert len({c.name for c in plan.columns}) == 5
    assert [c.path for c in plan.columns] == ["/a\nb", "/a_b", "/", "/a~1b", "/~0"]
    assert list(extract_rows(records, plan))[0]["a_b"] == 1


def test_array_selection_automatically_binds_row_path():
    schema = inspect_records([{"items": [{"sku": "A"}]}])
    for selection in ("/items", "/items/sku"):
        plan = make_plan(schema, [selection])
        assert plan.row_path == "/items"
        assert plan.columns[0].source == "item"
        assert plan.columns[0].path == "/sku"


def test_object_array_selection_preserves_missing_fields_in_separate_rows():
    records = [{"items": [{"sku": "A"}, {"quantity": 2}, {"sku": None}]}]
    plan = make_plan(inspect_records(records), ["/items"])
    assert list(extract_rows(records, plan)) == [
        {"items_sku": "A", "items_quantity": None},
        {"items_sku": None, "items_quantity": 2},
        {"items_sku": None, "items_quantity": None},
    ]


def test_mixed_object_scalar_array_cannot_silently_drop_values():
    schema = inspect_records([{"items": [{"sku": "A"}, 7]}])
    with pytest.raises(ParserError, match="Mixed object/scalar"):
        make_plan(schema, ["/items"])


def test_mixed_container_scalar_field_cannot_silently_drop_values():
    schema = inspect_records([{"x": {"a": 1}}, {"x": "value"}])
    with pytest.raises(ParserError, match="Mixed object/scalar"):
        make_plan(schema, ["/x"])


def test_unknown_selection_does_not_become_empty_column():
    with pytest.raises(ParserError, match="not observed"):
        make_plan(inspect_records([{"a": 1}]), ["/typo"])


def test_scalar_array_produces_one_row_per_element():
    records = [{"id": 1, "tags": ["A", None, "C"]}]
    plan = make_plan(inspect_records(records), ["/id", "/tags"])
    assert list(extract_rows(records, plan)) == [
        {"id": 1, "tags": "A"},
        {"id": 1, "tags": None},
        {"id": 1, "tags": "C"},
    ]


def test_six_products_repeat_parent_and_keep_sibling_fields_together():
    products = [{"sku": f"SKU-{i}", "quantity": i} for i in range(1, 7)]
    records = [{"id": 101, "customer": {"name": "Kim"}, "items": products}]
    plan = make_plan(
        inspect_records(records), ["/id", "/customer", "/items/sku", "/items/quantity"]
    )
    assert list(extract_rows(records, plan)) == [
        {"id": 101, "customer_name": "Kim", "items_sku": f"SKU-{i}", "items_quantity": i}
        for i in range(1, 7)
    ]


@pytest.mark.parametrize("size", [0, 1, 6])
def test_two_sibling_arrays_are_rejected_regardless_of_current_size(size):
    records = [{"items": [{"sku": "A"}] * size, "payments": [{"method": "card"}] * size}]
    with pytest.raises(ParserError, match="Multiple selected array paths.*items.*payments"):
        make_plan(inspect_records(records), ["/items", "/payments"])


def test_leaf_selections_also_detect_two_array_ancestors():
    records = [{"items": [{"sku": "A"}], "payments": [{"method": "card"}]}]
    with pytest.raises(ParserError, match="Multiple selected array paths"):
        make_plan(inspect_records(records), ["/items/sku", "/payments/method"])


def test_nested_arrays_are_rejected():
    records = [{"items": [{"sku": "A", "options": [{"name": "red"}]}]}]
    with pytest.raises(ParserError, match="Multiple selected array paths.*items/options"):
        make_plan(inspect_records(records), ["/items/options/name"])


@pytest.mark.parametrize("values", [[[1, 2]], [[]], [[{"sku": "A"}]]])
def test_anonymous_array_nesting_is_rejected(values):
    with pytest.raises(ParserError, match="Multiple selected array paths"):
        make_plan(inspect_records([{"items": values}]), ["/items"])


def test_unselected_arrays_do_not_cause_rejection():
    records = [{"id": 1, "items": [{"sku": "A", "options": [[1]]}], "payments": [1, 2]}]
    plan = make_plan(inspect_records(records), ["/id", "/items/sku"])
    assert list(extract_rows(records, plan)) == [{"id": 1, "items_sku": "A"}]


def test_selecting_object_expands_all_descendants_before_array_validation():
    records = [{"order": {"items": [1], "payments": [2]}}]
    with pytest.raises(ParserError, match="Multiple selected array paths"):
        make_plan(inspect_records(records), ["/order"])


def test_arrays_in_separate_records_are_still_a_structural_conflict():
    records = [{"items": [1]}, {"payments": [2]}]
    with pytest.raises(ParserError, match="Multiple selected array paths"):
        make_plan(inspect_records(records), ["/items", "/payments"])


def test_engine_direct_call_rejects_second_array_before_first_row():
    plan = Plan(
        row_path="/items",
        columns=[
            Column(name="sku", path="/sku", source="item"),
            Column(name="payment", path="/payments"),
        ],
    )
    rows = extract_rows([{"items": [{"sku": "A"}], "payments": [1]}], plan)
    with pytest.raises(ParserError, match="Multiple selected array paths"):
        next(rows)


def test_engine_direct_call_cannot_hide_second_array_with_an_index():
    plan = Plan(
        row_path="/items",
        columns=[
            Column(name="sku", path="/sku", source="item"),
            Column(name="payment", path="/payments/0"),
        ],
    )
    with pytest.raises(ParserError, match="Multiple selected array paths"):
        next(extract_rows([{"items": [{"sku": "A"}], "payments": [1]}], plan))


def test_item_rows_keep_parent_context_and_drop_empty_arrays():
    records = [{"id": 1, "items": [{"sku": "A"}, {"sku": "B"}]}, {"id": 2, "items": []}]
    plan = Plan(
        row_path="/items",
        columns=[Column(name="id", path="/id"), Column(name="sku", path="/sku", source="item")],
    )
    assert list(extract_rows(records, plan)) == [{"id": 1, "sku": "A"}, {"id": 1, "sku": "B"}]


def test_missing_error_is_different_from_explicit_null():
    plan = Plan(columns=[Column(name="x", path="/x")], missing="error")
    assert list(extract_rows([{"x": None}], plan)) == [{"x": None}]
    with pytest.raises(ParserError, match="Record 1.*Column 'x'.*Missing"):
        list(extract_rows([{}], plan))


def test_container_not_silently_cast_to_scalar():
    plan = Plan(columns=[Column(name="x", path="/x")])
    with pytest.raises(ParserError, match="Container value"):
        list(extract_rows([{"x": {"a": 1}}], plan))


@pytest.mark.parametrize(
    "data",
    [
        {"columns": []},
        {"columns": [{"name": "x", "path": "/x"}], "typo": True},
        {"columns": [{"name": "x", "path": "/x", "source": "item"}]},
        {"columns": [{"name": "x", "path": "/x"}, {"name": "x", "path": "/y"}]},
        {"columns": [{"name": "x", "path": "/x"}], "sam": {"delimiter": "\n"}},
        {"columns": [{"name": "x", "path": "/x"}], "sam": {"record_type": "FIXED"}},
        {"row_path": "/items", "columns": [{"name": "x", "path": "/items/sku"}]},
        {"columns": [{"name": "x", "path": "/x", "mode": "join"}]},
        {"columns": [{"name": "x", "path": "/x", "mode": "json"}]},
    ],
)
def test_invalid_plans_fail_early(data):
    with pytest.raises((ValidationError, ParserError)):
        Plan.model_validate(data)
