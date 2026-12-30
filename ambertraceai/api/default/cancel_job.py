from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.job_out import JobOut
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import Response


def _get_kwargs(
    id: int,
) -> dict[str, Any]:

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/api/v1/jobs/{id}/cancel".format(
            id=quote(str(id), safe=""),
        ),
    }

    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> JobOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = JobOut.from_dict(response.json())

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
) -> Response[JobOut | PaymentRequiredError | list[ValidationErrorModel]]:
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
) -> Response[JobOut | PaymentRequiredError | list[ValidationErrorModel]]:
    r"""Cancel a job

     Cancels a pending or running async job (symbolic forecast, prediction training, ontology build, rule
    suggestion/discovery). The job is marked failed with error_message \"Cancelled by user.\" so an
    identical forecast request is no longer de-duplicated onto it; a cancelled training job also
    releases its prediction config so training can be started again. Work already underway may run to
    its end but the job stays failed. Returns the updated job. 404 when the job is not found or not
    visible to the caller; 409 when the job has already completed or failed. Platform build and cleaning
    jobs are not cancellable here (404).

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[JobOut | PaymentRequiredError | list[ValidationErrorModel]]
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
) -> JobOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    r"""Cancel a job

     Cancels a pending or running async job (symbolic forecast, prediction training, ontology build, rule
    suggestion/discovery). The job is marked failed with error_message \"Cancelled by user.\" so an
    identical forecast request is no longer de-duplicated onto it; a cancelled training job also
    releases its prediction config so training can be started again. Work already underway may run to
    its end but the job stays failed. Returns the updated job. 404 when the job is not found or not
    visible to the caller; 409 when the job has already completed or failed. Platform build and cleaning
    jobs are not cancellable here (404).

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        JobOut | PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        client=client,
    ).parsed


async def asyncio_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
) -> Response[JobOut | PaymentRequiredError | list[ValidationErrorModel]]:
    r"""Cancel a job

     Cancels a pending or running async job (symbolic forecast, prediction training, ontology build, rule
    suggestion/discovery). The job is marked failed with error_message \"Cancelled by user.\" so an
    identical forecast request is no longer de-duplicated onto it; a cancelled training job also
    releases its prediction config so training can be started again. Work already underway may run to
    its end but the job stays failed. Returns the updated job. 404 when the job is not found or not
    visible to the caller; 409 when the job has already completed or failed. Platform build and cleaning
    jobs are not cancellable here (404).

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[JobOut | PaymentRequiredError | list[ValidationErrorModel]]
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
) -> JobOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    r"""Cancel a job

     Cancels a pending or running async job (symbolic forecast, prediction training, ontology build, rule
    suggestion/discovery). The job is marked failed with error_message \"Cancelled by user.\" so an
    identical forecast request is no longer de-duplicated onto it; a cancelled training job also
    releases its prediction config so training can be started again. Work already underway may run to
    its end but the job stays failed. Returns the updated job. 404 when the job is not found or not
    visible to the caller; 409 when the job has already completed or failed. Platform build and cleaning
    jobs are not cancellable here (404).

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        JobOut | PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            id=id,
            client=client,
        )
    ).parsed
