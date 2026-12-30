from http import HTTPStatus
from typing import Any

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.payment_required_error import PaymentRequiredError
from ...models.prune_drafts_out import PruneDraftsOut
from ...models.prune_drafts_request import PruneDraftsRequest
from ...models.validation_error_model import ValidationErrorModel
from ...types import Response


def _get_kwargs(
    *,
    body: PruneDraftsRequest,
) -> dict[str, Any]:
    headers: dict[str, Any] = {}

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/api/v1/domains/prune-drafts",
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> PaymentRequiredError | PruneDraftsOut | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = PruneDraftsOut.from_dict(response.json())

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
) -> Response[PaymentRequiredError | PruneDraftsOut | list[ValidationErrorModel]]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: PruneDraftsRequest,
) -> Response[PaymentRequiredError | PruneDraftsOut | list[ValidationErrorModel]]:
    """Prune abandoned draft domains

     Deletes YOUR organisation's abandoned draft domains: status draft, created more than older_than_days
    ago (0 = all), with NO dataset and NO platform, and that you may delete (same authority as Delete
    domain). Anything holding a dataset or platform, any non-draft domain, and other users' private
    domains are never touched. Returns the number reaped.

    Args:
        body (PruneDraftsRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | PruneDraftsOut | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        body=body,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    *,
    client: AuthenticatedClient | Client,
    body: PruneDraftsRequest,
) -> PaymentRequiredError | PruneDraftsOut | list[ValidationErrorModel] | None:
    """Prune abandoned draft domains

     Deletes YOUR organisation's abandoned draft domains: status draft, created more than older_than_days
    ago (0 = all), with NO dataset and NO platform, and that you may delete (same authority as Delete
    domain). Anything holding a dataset or platform, any non-draft domain, and other users' private
    domains are never touched. Returns the number reaped.

    Args:
        body (PruneDraftsRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | PruneDraftsOut | list[ValidationErrorModel]
    """

    return sync_detailed(
        client=client,
        body=body,
    ).parsed


async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: PruneDraftsRequest,
) -> Response[PaymentRequiredError | PruneDraftsOut | list[ValidationErrorModel]]:
    """Prune abandoned draft domains

     Deletes YOUR organisation's abandoned draft domains: status draft, created more than older_than_days
    ago (0 = all), with NO dataset and NO platform, and that you may delete (same authority as Delete
    domain). Anything holding a dataset or platform, any non-draft domain, and other users' private
    domains are never touched. Returns the number reaped.

    Args:
        body (PruneDraftsRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | PruneDraftsOut | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        body=body,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    body: PruneDraftsRequest,
) -> PaymentRequiredError | PruneDraftsOut | list[ValidationErrorModel] | None:
    """Prune abandoned draft domains

     Deletes YOUR organisation's abandoned draft domains: status draft, created more than older_than_days
    ago (0 = all), with NO dataset and NO platform, and that you may delete (same authority as Delete
    domain). Anything holding a dataset or platform, any non-draft domain, and other users' private
    domains are never touched. Returns the number reaped.

    Args:
        body (PruneDraftsRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | PruneDraftsOut | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            client=client,
            body=body,
        )
    ).parsed
