from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.feedback_log_entry import FeedbackLogEntry
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import UNSET, Response, Unset


def _get_kwargs(
    id: int,
    *,
    limit: int | Unset = 50,
) -> dict[str, Any]:

    params: dict[str, Any] = {}

    params["limit"] = limit

    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/platforms/{id}/feedback-log".format(
            id=quote(str(id), safe=""),
        ),
        "params": params,
    }

    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> FeedbackLogEntry | PaymentRequiredError | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = FeedbackLogEntry.from_dict(response.json())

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
) -> Response[FeedbackLogEntry | PaymentRequiredError | list[ValidationErrorModel]]:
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
    limit: int | Unset = 50,
) -> Response[FeedbackLogEntry | PaymentRequiredError | list[ValidationErrorModel]]:
    """Get feedback log

     Returns the approval/rejection history for rule suggestions on this platform, including decision
    reasons and rule snapshots at the time of the decision.

    Args:
        id (int): Resource ID
        limit (int | Unset): Maximum number of entries to return. Default: 50.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[FeedbackLogEntry | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        limit=limit,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
) -> FeedbackLogEntry | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get feedback log

     Returns the approval/rejection history for rule suggestions on this platform, including decision
    reasons and rule snapshots at the time of the decision.

    Args:
        id (int): Resource ID
        limit (int | Unset): Maximum number of entries to return. Default: 50.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        FeedbackLogEntry | PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        client=client,
        limit=limit,
    ).parsed


async def asyncio_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
) -> Response[FeedbackLogEntry | PaymentRequiredError | list[ValidationErrorModel]]:
    """Get feedback log

     Returns the approval/rejection history for rule suggestions on this platform, including decision
    reasons and rule snapshots at the time of the decision.

    Args:
        id (int): Resource ID
        limit (int | Unset): Maximum number of entries to return. Default: 50.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[FeedbackLogEntry | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        limit=limit,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
) -> FeedbackLogEntry | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get feedback log

     Returns the approval/rejection history for rule suggestions on this platform, including decision
    reasons and rule snapshots at the time of the decision.

    Args:
        id (int): Resource ID
        limit (int | Unset): Maximum number of entries to return. Default: 50.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        FeedbackLogEntry | PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            id=id,
            client=client,
            limit=limit,
        )
    ).parsed
