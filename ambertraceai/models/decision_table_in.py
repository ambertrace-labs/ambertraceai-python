from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeVar, cast

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..models.decision_table_in_mode import DecisionTableInMode
from ..types import UNSET, Unset

if TYPE_CHECKING:
    from ..models.decision_table_in_absent_verdicts_type_0 import DecisionTableInAbsentVerdictsType0
    from ..models.decision_table_row_in import DecisionTableRowIn


T = TypeVar("T", bound="DecisionTableIn")


@_attrs_define
class DecisionTableIn:
    """
    Attributes:
        rows (list[DecisionTableRowIn]): The table rows (2-50).
        absent_verdicts (DecisionTableInAbsentVerdictsType0 | None | Unset): What an ABSENT input decides, per field: a
            row label or id, or 'indeterminate' (block and ask the caller to acknowledge). A field left undeclared defaults
            to 'indeterminate'.
        mode (DecisionTableInMode | Unset): 'ladder' (>= 2 rows, one default, distinct orders) or 'partition' (mutually
            exclusive cells: no default/order/permits). Default: DecisionTableInMode.LADDER.
    """

    rows: list[DecisionTableRowIn]
    absent_verdicts: DecisionTableInAbsentVerdictsType0 | None | Unset = UNSET
    mode: DecisionTableInMode | Unset = DecisionTableInMode.LADDER
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        from ..models.decision_table_in_absent_verdicts_type_0 import DecisionTableInAbsentVerdictsType0

        rows = []
        for rows_item_data in self.rows:
            rows_item = rows_item_data.to_dict()
            rows.append(rows_item)

        absent_verdicts: dict[str, Any] | None | Unset
        if isinstance(self.absent_verdicts, Unset):
            absent_verdicts = UNSET
        elif isinstance(self.absent_verdicts, DecisionTableInAbsentVerdictsType0):
            absent_verdicts = self.absent_verdicts.to_dict()
        else:
            absent_verdicts = self.absent_verdicts

        mode: str | Unset = UNSET
        if not isinstance(self.mode, Unset):
            mode = self.mode.value

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "rows": rows,
            }
        )
        if absent_verdicts is not UNSET:
            field_dict["absent_verdicts"] = absent_verdicts
        if mode is not UNSET:
            field_dict["mode"] = mode

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.decision_table_in_absent_verdicts_type_0 import DecisionTableInAbsentVerdictsType0
        from ..models.decision_table_row_in import DecisionTableRowIn

        d = dict(src_dict)
        rows = []
        _rows = d.pop("rows")
        for rows_item_data in _rows:
            rows_item = DecisionTableRowIn.from_dict(rows_item_data)

            rows.append(rows_item)

        def _parse_absent_verdicts(data: object) -> DecisionTableInAbsentVerdictsType0 | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, dict):
                    raise TypeError()
                absent_verdicts_type_0 = DecisionTableInAbsentVerdictsType0.from_dict(data)

                return absent_verdicts_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(DecisionTableInAbsentVerdictsType0 | None | Unset, data)

        absent_verdicts = _parse_absent_verdicts(d.pop("absent_verdicts", UNSET))

        _mode = d.pop("mode", UNSET)
        mode: DecisionTableInMode | Unset
        if isinstance(_mode, Unset):
            mode = UNSET
        else:
            mode = DecisionTableInMode(_mode)

        decision_table_in = cls(
            rows=rows,
            absent_verdicts=absent_verdicts,
            mode=mode,
        )

        decision_table_in.additional_properties = d
        return decision_table_in

    @property
    def additional_keys(self) -> list[str]:
        return list(self.additional_properties.keys())

    def __getitem__(self, key: str) -> Any:
        return self.additional_properties[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.additional_properties[key] = value

    def __delitem__(self, key: str) -> None:
        del self.additional_properties[key]

    def __contains__(self, key: str) -> bool:
        return key in self.additional_properties
