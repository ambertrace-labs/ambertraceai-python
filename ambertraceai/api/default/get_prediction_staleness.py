from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.payment_required_error import PaymentRequiredError
from ...models.staleness_out import StalenessOut
from ...models.validation_error_model import ValidationErrorModel
from ...types import Response


def _get_kwargs(
    id: int,
    cid: int,
) -> dict[str, Any]:

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/platforms/{id}/prediction-configs/{cid}/staleness".format(
            id=quote(str(id), safe=""),
            cid=quote(str(cid), safe=""),
        ),
    }

    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> PaymentRequiredError | StalenessOut | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = StalenessOut.from_dict(response.json())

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
) -> Response[PaymentRequiredError | StalenessOut | list[ValidationErrorModel]]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    id: int,
    cid: int,
    *,
    client: AuthenticatedClient | Client,
) -> Response[PaymentRequiredError | StalenessOut | list[ValidationErrorModel]]:
    """Check whether training data changed since the active model was trained

     Compares a content fingerprint of the datasets a retrain would use now against the fingerprint
    recorded when the active model was trained. `data_changed` is true when they differ, so a recurring
    job can retrain only when the data actually changed. Reads dataset files only; the model is not
    loaded. Returns 404 when the config has no active model.

    Args:
        id (int): Platform ID
        cid (int): Prediction config ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | StalenessOut | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        cid=cid,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    id: int,
    cid: int,
    *,
    client: AuthenticatedClient | Client,
) -> PaymentRequiredError | StalenessOut | list[ValidationErrorModel] | None:
    """Check whether training data changed since the active model was trained

     Compares a content fingerprint of the datasets a retrain would use now against the fingerprint
    recorded when the active model was trained. `data_changed` is true when they differ, so a recurring
    job can retrain only when the data actually changed. Reads dataset files only; the model is not
    loaded. Returns 404 when the config has no active model.

    Args:
        id (int): Platform ID
        cid (int): Prediction config ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | StalenessOut | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        cid=cid,
        client=client,
    ).parsed


async def asyncio_detailed(
    id: int,
    cid: int,
    *,
    client: AuthenticatedClient | Client,
) -> Response[PaymentRequiredError | StalenessOut | list[ValidationErrorModel]]:
    """Check whether training data changed since the active model was trained

     Compares a content fingerprint of the datasets a retrain would use now against the fingerprint
    recorded when the active model was trained. `data_changed` is true when they differ, so a recurring
    job can retrain only when the data actually changed. Reads dataset files only; the model is not
    loaded. Returns 404 when the config has no active model.

    Args:
        id (int): Platform ID
        cid (int): Prediction config ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | StalenessOut | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        cid=cid,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    id: int,
    cid: int,
    *,
    client: AuthenticatedClient | Client,
) -> PaymentRequiredError | StalenessOut | list[ValidationErrorModel] | None:
    """Check whether training data changed since the active model was trained

     Compares a content fingerprint of the datasets a retrain would use now against the fingerprint
    recorded when the active model was trained. `data_changed` is true when they differ, so a recurring
    job can retrain only when the data actually changed. Reads dataset files only; the model is not
    loaded. Returns 404 when the config has no active model.

    Args:
        id (int): Platform ID
        cid (int): Prediction config ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | StalenessOut | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            id=id,
            cid=cid,
            client=client,
        )
    ).parsed
