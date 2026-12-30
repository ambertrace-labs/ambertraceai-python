from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import Response


def _get_kwargs(
    job_id: str,
) -> dict[str, Any]:

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/agent-policy-gate/policy/jobs/{job_id}".format(
            job_id=quote(str(job_id), safe=""),
        ),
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
    job_id: str,
    *,
    client: AuthenticatedClient | Client,
) -> Response[PaymentRequiredError | list[ValidationErrorModel]]:
    r"""Poll a background policy-compile job

     Returns the status of a policy-compile job started by POST /agent-policy-gate/policy. While running:
    status=\"processing\". On completion one of: \"done\" (platform + admitted/rejected controls),
    \"vacuous\" (no valid controls — existing policy unchanged), \"unavailable\" (compiler temporarily
    down — retry), or \"error\". Org-scoped (404 for another org's job). Feature-flagged.

    Args:
        job_id (str): Policy-compile job id

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        job_id=job_id,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    job_id: str,
    *,
    client: AuthenticatedClient | Client,
) -> PaymentRequiredError | list[ValidationErrorModel] | None:
    r"""Poll a background policy-compile job

     Returns the status of a policy-compile job started by POST /agent-policy-gate/policy. While running:
    status=\"processing\". On completion one of: \"done\" (platform + admitted/rejected controls),
    \"vacuous\" (no valid controls — existing policy unchanged), \"unavailable\" (compiler temporarily
    down — retry), or \"error\". Org-scoped (404 for another org's job). Feature-flagged.

    Args:
        job_id (str): Policy-compile job id

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        job_id=job_id,
        client=client,
    ).parsed


async def asyncio_detailed(
    job_id: str,
    *,
    client: AuthenticatedClient | Client,
) -> Response[PaymentRequiredError | list[ValidationErrorModel]]:
    r"""Poll a background policy-compile job

     Returns the status of a policy-compile job started by POST /agent-policy-gate/policy. While running:
    status=\"processing\". On completion one of: \"done\" (platform + admitted/rejected controls),
    \"vacuous\" (no valid controls — existing policy unchanged), \"unavailable\" (compiler temporarily
    down — retry), or \"error\". Org-scoped (404 for another org's job). Feature-flagged.

    Args:
        job_id (str): Policy-compile job id

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        job_id=job_id,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    job_id: str,
    *,
    client: AuthenticatedClient | Client,
) -> PaymentRequiredError | list[ValidationErrorModel] | None:
    r"""Poll a background policy-compile job

     Returns the status of a policy-compile job started by POST /agent-policy-gate/policy. While running:
    status=\"processing\". On completion one of: \"done\" (platform + admitted/rejected controls),
    \"vacuous\" (no valid controls — existing policy unchanged), \"unavailable\" (compiler temporarily
    down — retry), or \"error\". Org-scoped (404 for another org's job). Feature-flagged.

    Args:
        job_id (str): Policy-compile job id

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            job_id=job_id,
            client=client,
        )
    ).parsed
