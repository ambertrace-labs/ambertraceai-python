from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.dataset_preview import DatasetPreview
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import UNSET, Response, Unset


def _get_kwargs(
    id: int,
    *,
    rows: int | Unset = 50,
    offset: int | Unset = 0,
    tail: int | None | Unset = UNSET,
) -> dict[str, Any]:

    params: dict[str, Any] = {}

    params["rows"] = rows

    params["offset"] = offset

    json_tail: int | None | Unset
    if isinstance(tail, Unset):
        json_tail = UNSET
    else:
        json_tail = tail
    params["tail"] = json_tail

    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/datasets/{id}/preview".format(
            id=quote(str(id), safe=""),
        ),
        "params": params,
    }

    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> DatasetPreview | PaymentRequiredError | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = DatasetPreview.from_dict(response.json())

        return response_200

    if response.status_code == 402:
        response_402 = PaymentRequiredError.from_dict(response.json())

        return response_402

    if response.status_code == 422:
        response_422 = []
        _response_422 = response.json()
        for response_422_item_data in _response_422:
            response_422_item = ValidationErrorModel.from_dict(response_422_item_data)

            response_422.append(response_422_item)

        return response_422

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> Response[DatasetPreview | PaymentRequiredError | list[ValidationErrorModel]]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    rows: int | Unset = 50,
    offset: int | Unset = 0,
    tail: int | None | Unset = UNSET,
) -> Response[DatasetPreview | PaymentRequiredError | list[ValidationErrorModel]]:
    """Preview dataset

     Reads rows of a dataset (also the paginated raw export for connector-fetched datasets). The dataset
    must be in 'ingested' or 'ready' status. Query parameters: 'rows' (page size, default 50, max
    10000); 'offset' (rows to skip from the start, default 0); 'tail' (return the LAST N rows, max 10000
    -- the read-latest use case; overrides 'offset'). The response carries 'total_rows' and the 'offset'
    of the first returned row.

    Args:
        id (int): Resource ID
        rows (int | Unset): Page size (default 50, clamped to 0-10000). Default: 50.
        offset (int | Unset): Rows to skip from the start (default 0, clamped to >= 0). Default:
            0.
        tail (int | None | Unset): Return the LAST N rows (clamped to 0-10000); overrides
            'offset'.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DatasetPreview | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        rows=rows,
        offset=offset,
        tail=tail,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    rows: int | Unset = 50,
    offset: int | Unset = 0,
    tail: int | None | Unset = UNSET,
) -> DatasetPreview | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Preview dataset

     Reads rows of a dataset (also the paginated raw export for connector-fetched datasets). The dataset
    must be in 'ingested' or 'ready' status. Query parameters: 'rows' (page size, default 50, max
    10000); 'offset' (rows to skip from the start, default 0); 'tail' (return the LAST N rows, max 10000
    -- the read-latest use case; overrides 'offset'). The response carries 'total_rows' and the 'offset'
    of the first returned row.

    Args:
        id (int): Resource ID
        rows (int | Unset): Page size (default 50, clamped to 0-10000). Default: 50.
        offset (int | Unset): Rows to skip from the start (default 0, clamped to >= 0). Default:
            0.
        tail (int | None | Unset): Return the LAST N rows (clamped to 0-10000); overrides
            'offset'.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DatasetPreview | PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        client=client,
        rows=rows,
        offset=offset,
        tail=tail,
    ).parsed


async def asyncio_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    rows: int | Unset = 50,
    offset: int | Unset = 0,
    tail: int | None | Unset = UNSET,
) -> Response[DatasetPreview | PaymentRequiredError | list[ValidationErrorModel]]:
    """Preview dataset

     Reads rows of a dataset (also the paginated raw export for connector-fetched datasets). The dataset
    must be in 'ingested' or 'ready' status. Query parameters: 'rows' (page size, default 50, max
    10000); 'offset' (rows to skip from the start, default 0); 'tail' (return the LAST N rows, max 10000
    -- the read-latest use case; overrides 'offset'). The response carries 'total_rows' and the 'offset'
    of the first returned row.

    Args:
        id (int): Resource ID
        rows (int | Unset): Page size (default 50, clamped to 0-10000). Default: 50.
        offset (int | Unset): Rows to skip from the start (default 0, clamped to >= 0). Default:
            0.
        tail (int | None | Unset): Return the LAST N rows (clamped to 0-10000); overrides
            'offset'.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DatasetPreview | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        rows=rows,
        offset=offset,
        tail=tail,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    rows: int | Unset = 50,
    offset: int | Unset = 0,
    tail: int | None | Unset = UNSET,
) -> DatasetPreview | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Preview dataset

     Reads rows of a dataset (also the paginated raw export for connector-fetched datasets). The dataset
    must be in 'ingested' or 'ready' status. Query parameters: 'rows' (page size, default 50, max
    10000); 'offset' (rows to skip from the start, default 0); 'tail' (return the LAST N rows, max 10000
    -- the read-latest use case; overrides 'offset'). The response carries 'total_rows' and the 'offset'
    of the first returned row.

    Args:
        id (int): Resource ID
        rows (int | Unset): Page size (default 50, clamped to 0-10000). Default: 50.
        offset (int | Unset): Rows to skip from the start (default 0, clamped to >= 0). Default:
            0.
        tail (int | None | Unset): Return the LAST N rows (clamped to 0-10000); overrides
            'offset'.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DatasetPreview | PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            id=id,
            client=client,
            rows=rows,
            offset=offset,
            tail=tail,
        )
    ).parsed
