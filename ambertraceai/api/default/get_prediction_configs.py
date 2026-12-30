from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.payment_required_error import PaymentRequiredError
from ...models.prediction_config_out import PredictionConfigOut
from ...models.validation_error_model import ValidationErrorModel
from ...types import Response


def _get_kwargs(
    id: int,
) -> dict[str, Any]:

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/platforms/{id}/prediction-configs".format(
            id=quote(str(id), safe=""),
        ),
    }

    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> PaymentRequiredError | PredictionConfigOut | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = PredictionConfigOut.from_dict(response.json())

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
) -> Response[PaymentRequiredError | PredictionConfigOut | list[ValidationErrorModel]]:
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
) -> Response[PaymentRequiredError | PredictionConfigOut | list[ValidationErrorModel]]:
    r"""List prediction configs

     Returns every prediction config (both timeseries and cross_sectional) belonging to this platform,
    including their current training status. Use this to discover available configs before calling
    predict.

    Capability gating: requires the \"predictions\" capability (see GET /api/v1/capabilities). Returns
    403 capability_disabled when the capability is not enabled for the org.

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | PredictionConfigOut | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    id: int,
    *,
    client: AuthenticatedClient | Client,
) -> PaymentRequiredError | PredictionConfigOut | list[ValidationErrorModel] | None:
    r"""List prediction configs

     Returns every prediction config (both timeseries and cross_sectional) belonging to this platform,
    including their current training status. Use this to discover available configs before calling
    predict.

    Capability gating: requires the \"predictions\" capability (see GET /api/v1/capabilities). Returns
    403 capability_disabled when the capability is not enabled for the org.

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | PredictionConfigOut | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        client=client,
    ).parsed


async def asyncio_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
) -> Response[PaymentRequiredError | PredictionConfigOut | list[ValidationErrorModel]]:
    r"""List prediction configs

     Returns every prediction config (both timeseries and cross_sectional) belonging to this platform,
    including their current training status. Use this to discover available configs before calling
    predict.

    Capability gating: requires the \"predictions\" capability (see GET /api/v1/capabilities). Returns
    403 capability_disabled when the capability is not enabled for the org.

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | PredictionConfigOut | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    id: int,
    *,
    client: AuthenticatedClient | Client,
) -> PaymentRequiredError | PredictionConfigOut | list[ValidationErrorModel] | None:
    r"""List prediction configs

     Returns every prediction config (both timeseries and cross_sectional) belonging to this platform,
    including their current training status. Use this to discover available configs before calling
    predict.

    Capability gating: requires the \"predictions\" capability (see GET /api/v1/capabilities). Returns
    403 capability_disabled when the capability is not enabled for the org.

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | PredictionConfigOut | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            id=id,
            client=client,
        )
    ).parsed
