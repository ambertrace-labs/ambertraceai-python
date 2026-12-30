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
        "url": "/api/v1/agent-policy-gate",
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
    """Agent policy gate status + the org's live verified policy

     Returns whether the gate is enabled, the org's verified agent-policy platform (null until
    authored/seeded), the live policy_text, the admitted controls (in plain English), the declared INPUT
    fields an action must supply (for templating a test form), the decision vocabulary (if any), and any
    advisory soundness findings on the live policy (non-gating — they never affect a decision). Feature-
    flagged; 404 when disabled (so the console nav can probe-and-hide).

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
    """Agent policy gate status + the org's live verified policy

     Returns whether the gate is enabled, the org's verified agent-policy platform (null until
    authored/seeded), the live policy_text, the admitted controls (in plain English), the declared INPUT
    fields an action must supply (for templating a test form), the decision vocabulary (if any), and any
    advisory soundness findings on the live policy (non-gating — they never affect a decision). Feature-
    flagged; 404 when disabled (so the console nav can probe-and-hide).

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
    """Agent policy gate status + the org's live verified policy

     Returns whether the gate is enabled, the org's verified agent-policy platform (null until
    authored/seeded), the live policy_text, the admitted controls (in plain English), the declared INPUT
    fields an action must supply (for templating a test form), the decision vocabulary (if any), and any
    advisory soundness findings on the live policy (non-gating — they never affect a decision). Feature-
    flagged; 404 when disabled (so the console nav can probe-and-hide).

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
    """Agent policy gate status + the org's live verified policy

     Returns whether the gate is enabled, the org's verified agent-policy platform (null until
    authored/seeded), the live policy_text, the admitted controls (in plain English), the declared INPUT
    fields an action must supply (for templating a test form), the decision vocabulary (if any), and any
    advisory soundness findings on the live policy (non-gating — they never affect a decision). Feature-
    flagged; 404 when disabled (so the console nav can probe-and-hide).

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
