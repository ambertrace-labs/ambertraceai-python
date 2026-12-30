from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import UNSET, Response


def _get_kwargs(
    id: int,
    *,
    prediction_config_id: int,
) -> dict[str, Any]:

    params: dict[str, Any] = {}

    params["prediction_config_id"] = prediction_config_id

    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/platforms/{id}/discovered-prediction-rules".format(
            id=quote(str(id), safe=""),
        ),
        "params": params,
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
    id: int,
    *,
    client: AuthenticatedClient | Client,
    prediction_config_id: int,
) -> Response[PaymentRequiredError | list[ValidationErrorModel]]:
    """Get discovered prediction rules

     Returns the rules discovered for a prediction config — each accepted rule WITH its per-rule
    fire_rate and backtest delta (why it earns its place), plus a summary of how many candidates were
    rejected. Accepted rules are pending expert approval (is_active reflects that). Call after discovery
    completes (poll the discovery job first).

    Args:
        id (int): Resource ID
        prediction_config_id (int): The prediction config whose discovered rules to return.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        prediction_config_id=prediction_config_id,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    prediction_config_id: int,
) -> PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get discovered prediction rules

     Returns the rules discovered for a prediction config — each accepted rule WITH its per-rule
    fire_rate and backtest delta (why it earns its place), plus a summary of how many candidates were
    rejected. Accepted rules are pending expert approval (is_active reflects that). Call after discovery
    completes (poll the discovery job first).

    Args:
        id (int): Resource ID
        prediction_config_id (int): The prediction config whose discovered rules to return.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        client=client,
        prediction_config_id=prediction_config_id,
    ).parsed


async def asyncio_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    prediction_config_id: int,
) -> Response[PaymentRequiredError | list[ValidationErrorModel]]:
    """Get discovered prediction rules

     Returns the rules discovered for a prediction config — each accepted rule WITH its per-rule
    fire_rate and backtest delta (why it earns its place), plus a summary of how many candidates were
    rejected. Accepted rules are pending expert approval (is_active reflects that). Call after discovery
    completes (poll the discovery job first).

    Args:
        id (int): Resource ID
        prediction_config_id (int): The prediction config whose discovered rules to return.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        prediction_config_id=prediction_config_id,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    prediction_config_id: int,
) -> PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get discovered prediction rules

     Returns the rules discovered for a prediction config — each accepted rule WITH its per-rule
    fire_rate and backtest delta (why it earns its place), plus a summary of how many candidates were
    rejected. Accepted rules are pending expert approval (is_active reflects that). Call after discovery
    completes (poll the discovery job first).

    Args:
        id (int): Resource ID
        prediction_config_id (int): The prediction config whose discovered rules to return.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            id=id,
            client=client,
            prediction_config_id=prediction_config_id,
        )
    ).parsed
