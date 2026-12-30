from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.decision_provenance_response import DecisionProvenanceResponse
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import Response


def _get_kwargs(
    id: int,
    uuid: str,
) -> dict[str, Any]:

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/platforms/{id}/graph/provenance/{uuid}".format(
            id=quote(str(id), safe=""),
            uuid=quote(str(uuid), safe=""),
        ),
    }

    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> DecisionProvenanceResponse | PaymentRequiredError | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = DecisionProvenanceResponse.from_dict(response.json())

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
) -> Response[DecisionProvenanceResponse | PaymentRequiredError | list[ValidationErrorModel]]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    id: int,
    uuid: str,
    *,
    client: AuthenticatedClient | Client,
) -> Response[DecisionProvenanceResponse | PaymentRequiredError | list[ValidationErrorModel]]:
    """Decision provenance navigation

     Returns the provenance subtree for a decision: the decision node and all nodes it derived from
    (rules, datasets, forecasts) via derived_from edges. Used for audit navigation and compliance
    review.

    Args:
        id (int): Platform ID
        uuid (str): Node UUID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DecisionProvenanceResponse | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        uuid=uuid,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    id: int,
    uuid: str,
    *,
    client: AuthenticatedClient | Client,
) -> DecisionProvenanceResponse | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Decision provenance navigation

     Returns the provenance subtree for a decision: the decision node and all nodes it derived from
    (rules, datasets, forecasts) via derived_from edges. Used for audit navigation and compliance
    review.

    Args:
        id (int): Platform ID
        uuid (str): Node UUID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DecisionProvenanceResponse | PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        uuid=uuid,
        client=client,
    ).parsed


async def asyncio_detailed(
    id: int,
    uuid: str,
    *,
    client: AuthenticatedClient | Client,
) -> Response[DecisionProvenanceResponse | PaymentRequiredError | list[ValidationErrorModel]]:
    """Decision provenance navigation

     Returns the provenance subtree for a decision: the decision node and all nodes it derived from
    (rules, datasets, forecasts) via derived_from edges. Used for audit navigation and compliance
    review.

    Args:
        id (int): Platform ID
        uuid (str): Node UUID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DecisionProvenanceResponse | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        uuid=uuid,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    id: int,
    uuid: str,
    *,
    client: AuthenticatedClient | Client,
) -> DecisionProvenanceResponse | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Decision provenance navigation

     Returns the provenance subtree for a decision: the decision node and all nodes it derived from
    (rules, datasets, forecasts) via derived_from edges. Used for audit navigation and compliance
    review.

    Args:
        id (int): Platform ID
        uuid (str): Node UUID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DecisionProvenanceResponse | PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            id=id,
            uuid=uuid,
            client=client,
        )
    ).parsed
