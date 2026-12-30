from http import HTTPStatus
from typing import Any

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import Response


def _get_kwargs() -> dict[str, Any]:

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/capabilities",
    }

    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> PaymentRequiredError | list[ValidationErrorModel] | None:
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
) -> Response[PaymentRequiredError | list[ValidationErrorModel]]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
) -> Response[PaymentRequiredError | list[ValidationErrorModel]]:
    """Get caller org capabilities

     Returns the authenticated caller's organisation's effective capability set (chat, query,
    predictions) plus registry labels for UI display.  Always reachable -- no capability tag.

    Scope: user-scoped and session callers only.  Platform-scoped API keys receive 403 'forbidden'
    (scope-context precedent) because a platform key is bound to a single platform and has no org-wide
    visibility.  A platform-key caller should either use a user-scoped key for capability discovery, or
    have an org administrator communicate the enabled capability set out of band.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs()

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    *,
    client: AuthenticatedClient | Client,
) -> PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get caller org capabilities

     Returns the authenticated caller's organisation's effective capability set (chat, query,
    predictions) plus registry labels for UI display.  Always reachable -- no capability tag.

    Scope: user-scoped and session callers only.  Platform-scoped API keys receive 403 'forbidden'
    (scope-context precedent) because a platform key is bound to a single platform and has no org-wide
    visibility.  A platform-key caller should either use a user-scoped key for capability discovery, or
    have an org administrator communicate the enabled capability set out of band.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        client=client,
    ).parsed


async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
) -> Response[PaymentRequiredError | list[ValidationErrorModel]]:
    """Get caller org capabilities

     Returns the authenticated caller's organisation's effective capability set (chat, query,
    predictions) plus registry labels for UI display.  Always reachable -- no capability tag.

    Scope: user-scoped and session callers only.  Platform-scoped API keys receive 403 'forbidden'
    (scope-context precedent) because a platform key is bound to a single platform and has no org-wide
    visibility.  A platform-key caller should either use a user-scoped key for capability discovery, or
    have an org administrator communicate the enabled capability set out of band.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs()

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    *,
    client: AuthenticatedClient | Client,
) -> PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get caller org capabilities

     Returns the authenticated caller's organisation's effective capability set (chat, query,
    predictions) plus registry labels for UI display.  Always reachable -- no capability tag.

    Scope: user-scoped and session callers only.  Platform-scoped API keys receive 403 'forbidden'
    (scope-context precedent) because a platform key is bound to a single platform and has no org-wide
    visibility.  A platform-key caller should either use a user-scoped key for capability discovery, or
    have an org administrator communicate the enabled capability set out of band.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            client=client,
        )
    ).parsed
