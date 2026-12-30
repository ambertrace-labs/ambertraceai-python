from http import HTTPStatus
from typing import Any

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.dataset_out import DatasetOut
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import UNSET, Response, Unset


def _get_kwargs(
    *,
    limit: int | Unset = 50,
    offset: int | Unset = 0,
    q: None | str | Unset = UNSET,
    domain_id: int | None | Unset = UNSET,
    status: None | str | Unset = UNSET,
    sort: None | str | Unset = UNSET,
) -> dict[str, Any]:

    params: dict[str, Any] = {}

    params["limit"] = limit

    params["offset"] = offset

    json_q: None | str | Unset
    if isinstance(q, Unset):
        json_q = UNSET
    else:
        json_q = q
    params["q"] = json_q

    json_domain_id: int | None | Unset
    if isinstance(domain_id, Unset):
        json_domain_id = UNSET
    else:
        json_domain_id = domain_id
    params["domain_id"] = json_domain_id

    json_status: None | str | Unset
    if isinstance(status, Unset):
        json_status = UNSET
    else:
        json_status = status
    params["status"] = json_status

    json_sort: None | str | Unset
    if isinstance(sort, Unset):
        json_sort = UNSET
    else:
        json_sort = sort
    params["sort"] = json_sort

    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/datasets",
        "params": params,
    }

    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> DatasetOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = DatasetOut.from_dict(response.json())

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
) -> Response[DatasetOut | PaymentRequiredError | list[ValidationErrorModel]]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
    offset: int | Unset = 0,
    q: None | str | Unset = UNSET,
    domain_id: int | None | Unset = UNSET,
    status: None | str | Unset = UNSET,
    sort: None | str | Unset = UNSET,
) -> Response[DatasetOut | PaymentRequiredError | list[ValidationErrorModel]]:
    """List datasets

     Returns the datasets of domains visible to the caller, with limit/offset pagination
    (pagination.total is the true count) and domain_name on each row. Optional filters: q (case-
    insensitive substring of name or description), domain_id, status (comma-separated), sort (created |
    name | rows | status | updated; prefix '-' for descending; default -created).

    Args:
        limit (int | Unset):  Default: 50.
        offset (int | Unset):  Default: 0.
        q (None | str | Unset): Case-insensitive substring match on dataset name or description.
        domain_id (int | None | Unset): Only datasets of this domain.
        status (None | str | Unset): Comma-separated statuses (e.g. 'ingested,ready').
        sort (None | str | Unset): created | name | rows | status | updated; prefix '-' for
            descending. Default: -created.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DatasetOut | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        limit=limit,
        offset=offset,
        q=q,
        domain_id=domain_id,
        status=status,
        sort=sort,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
    offset: int | Unset = 0,
    q: None | str | Unset = UNSET,
    domain_id: int | None | Unset = UNSET,
    status: None | str | Unset = UNSET,
    sort: None | str | Unset = UNSET,
) -> DatasetOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    """List datasets

     Returns the datasets of domains visible to the caller, with limit/offset pagination
    (pagination.total is the true count) and domain_name on each row. Optional filters: q (case-
    insensitive substring of name or description), domain_id, status (comma-separated), sort (created |
    name | rows | status | updated; prefix '-' for descending; default -created).

    Args:
        limit (int | Unset):  Default: 50.
        offset (int | Unset):  Default: 0.
        q (None | str | Unset): Case-insensitive substring match on dataset name or description.
        domain_id (int | None | Unset): Only datasets of this domain.
        status (None | str | Unset): Comma-separated statuses (e.g. 'ingested,ready').
        sort (None | str | Unset): created | name | rows | status | updated; prefix '-' for
            descending. Default: -created.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DatasetOut | PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        client=client,
        limit=limit,
        offset=offset,
        q=q,
        domain_id=domain_id,
        status=status,
        sort=sort,
    ).parsed


async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
    offset: int | Unset = 0,
    q: None | str | Unset = UNSET,
    domain_id: int | None | Unset = UNSET,
    status: None | str | Unset = UNSET,
    sort: None | str | Unset = UNSET,
) -> Response[DatasetOut | PaymentRequiredError | list[ValidationErrorModel]]:
    """List datasets

     Returns the datasets of domains visible to the caller, with limit/offset pagination
    (pagination.total is the true count) and domain_name on each row. Optional filters: q (case-
    insensitive substring of name or description), domain_id, status (comma-separated), sort (created |
    name | rows | status | updated; prefix '-' for descending; default -created).

    Args:
        limit (int | Unset):  Default: 50.
        offset (int | Unset):  Default: 0.
        q (None | str | Unset): Case-insensitive substring match on dataset name or description.
        domain_id (int | None | Unset): Only datasets of this domain.
        status (None | str | Unset): Comma-separated statuses (e.g. 'ingested,ready').
        sort (None | str | Unset): created | name | rows | status | updated; prefix '-' for
            descending. Default: -created.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DatasetOut | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        limit=limit,
        offset=offset,
        q=q,
        domain_id=domain_id,
        status=status,
        sort=sort,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
    offset: int | Unset = 0,
    q: None | str | Unset = UNSET,
    domain_id: int | None | Unset = UNSET,
    status: None | str | Unset = UNSET,
    sort: None | str | Unset = UNSET,
) -> DatasetOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    """List datasets

     Returns the datasets of domains visible to the caller, with limit/offset pagination
    (pagination.total is the true count) and domain_name on each row. Optional filters: q (case-
    insensitive substring of name or description), domain_id, status (comma-separated), sort (created |
    name | rows | status | updated; prefix '-' for descending; default -created).

    Args:
        limit (int | Unset):  Default: 50.
        offset (int | Unset):  Default: 0.
        q (None | str | Unset): Case-insensitive substring match on dataset name or description.
        domain_id (int | None | Unset): Only datasets of this domain.
        status (None | str | Unset): Comma-separated statuses (e.g. 'ingested,ready').
        sort (None | str | Unset): created | name | rows | status | updated; prefix '-' for
            descending. Default: -created.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DatasetOut | PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            client=client,
            limit=limit,
            offset=offset,
            q=q,
            domain_id=domain_id,
            status=status,
            sort=sort,
        )
    ).parsed
