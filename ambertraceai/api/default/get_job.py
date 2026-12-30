from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.get_job_type_type_0 import GetJobTypeType0
from ...models.job_out import JobOut
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import UNSET, Response, Unset


def _get_kwargs(
    id: int,
    *,
    type_: GetJobTypeType0 | None | Unset = UNSET,
    include_result: bool | Unset = True,
) -> dict[str, Any]:

    params: dict[str, Any] = {}

    json_type_: None | str | Unset
    if isinstance(type_, Unset):
        json_type_ = UNSET
    elif isinstance(type_, GetJobTypeType0):
        json_type_ = type_.value
    else:
        json_type_ = type_
    params["type"] = json_type_

    params["include_result"] = include_result

    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/jobs/{id}".format(
            id=quote(str(id), safe=""),
        ),
        "params": params,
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
    type_: GetJobTypeType0 | None | Unset = UNSET,
    include_result: bool | Unset = True,
) -> Response[JobOut | PaymentRequiredError | list[ValidationErrorModel]]:
    """Get job status

     Polls the status of an async job (cleaning, platform build, ontology build, prediction training, or
    rule suggestion). Returns the job type, status (pending/running/completed/failed), progress
    percentage, current step, error message if failed, and a job-type-specific result payload when
    completed (rule-suggestion jobs carry stats, rejected_rules, and the stored suggestions; platform-
    build jobs carry build_quality — a customer-safe status (ok/warnings/needs_review) with severity-
    graded checks summarising whether the build produced a usable decision layer — alongside the
    underlying generation_diagnostics detail). Pass include_result=false for a slim status poll that
    omits the result payload; a running symbolic forecast reports its current step and a rising progress
    percentage. Use this to track async operations started by POST /datasets/{id}/clean, POST
    /platforms, POST /domains/{id}/build-ontology, POST /platforms/{id}/prediction-configs/{cid}/train,
    or POST /platforms/{id}/suggest-rules, or POST /domains/{id}/eval-config/suggest.

    Args:
        id (int): Resource ID
        type_ (GetJobTypeType0 | None | Unset): Job type hint. Pass "build" when polling a
            platform build job, "cleaning" when polling a dataset cleaning job. When omitted the
            endpoint searches all tables (generic Job first).
        include_result (bool | Unset): Set false for a slim status poll: the response omits the
            result payload (status, progress and step only). Fetch the full job once on completion.
            Default: True.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[JobOut | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        type_=type_,
        include_result=include_result,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    type_: GetJobTypeType0 | None | Unset = UNSET,
    include_result: bool | Unset = True,
) -> JobOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get job status

     Polls the status of an async job (cleaning, platform build, ontology build, prediction training, or
    rule suggestion). Returns the job type, status (pending/running/completed/failed), progress
    percentage, current step, error message if failed, and a job-type-specific result payload when
    completed (rule-suggestion jobs carry stats, rejected_rules, and the stored suggestions; platform-
    build jobs carry build_quality — a customer-safe status (ok/warnings/needs_review) with severity-
    graded checks summarising whether the build produced a usable decision layer — alongside the
    underlying generation_diagnostics detail). Pass include_result=false for a slim status poll that
    omits the result payload; a running symbolic forecast reports its current step and a rising progress
    percentage. Use this to track async operations started by POST /datasets/{id}/clean, POST
    /platforms, POST /domains/{id}/build-ontology, POST /platforms/{id}/prediction-configs/{cid}/train,
    or POST /platforms/{id}/suggest-rules, or POST /domains/{id}/eval-config/suggest.

    Args:
        id (int): Resource ID
        type_ (GetJobTypeType0 | None | Unset): Job type hint. Pass "build" when polling a
            platform build job, "cleaning" when polling a dataset cleaning job. When omitted the
            endpoint searches all tables (generic Job first).
        include_result (bool | Unset): Set false for a slim status poll: the response omits the
            result payload (status, progress and step only). Fetch the full job once on completion.
            Default: True.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        JobOut | PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        client=client,
        type_=type_,
        include_result=include_result,
    ).parsed


async def asyncio_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    type_: GetJobTypeType0 | None | Unset = UNSET,
    include_result: bool | Unset = True,
) -> Response[JobOut | PaymentRequiredError | list[ValidationErrorModel]]:
    """Get job status

     Polls the status of an async job (cleaning, platform build, ontology build, prediction training, or
    rule suggestion). Returns the job type, status (pending/running/completed/failed), progress
    percentage, current step, error message if failed, and a job-type-specific result payload when
    completed (rule-suggestion jobs carry stats, rejected_rules, and the stored suggestions; platform-
    build jobs carry build_quality — a customer-safe status (ok/warnings/needs_review) with severity-
    graded checks summarising whether the build produced a usable decision layer — alongside the
    underlying generation_diagnostics detail). Pass include_result=false for a slim status poll that
    omits the result payload; a running symbolic forecast reports its current step and a rising progress
    percentage. Use this to track async operations started by POST /datasets/{id}/clean, POST
    /platforms, POST /domains/{id}/build-ontology, POST /platforms/{id}/prediction-configs/{cid}/train,
    or POST /platforms/{id}/suggest-rules, or POST /domains/{id}/eval-config/suggest.

    Args:
        id (int): Resource ID
        type_ (GetJobTypeType0 | None | Unset): Job type hint. Pass "build" when polling a
            platform build job, "cleaning" when polling a dataset cleaning job. When omitted the
            endpoint searches all tables (generic Job first).
        include_result (bool | Unset): Set false for a slim status poll: the response omits the
            result payload (status, progress and step only). Fetch the full job once on completion.
            Default: True.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[JobOut | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        type_=type_,
        include_result=include_result,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    type_: GetJobTypeType0 | None | Unset = UNSET,
    include_result: bool | Unset = True,
) -> JobOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get job status

     Polls the status of an async job (cleaning, platform build, ontology build, prediction training, or
    rule suggestion). Returns the job type, status (pending/running/completed/failed), progress
    percentage, current step, error message if failed, and a job-type-specific result payload when
    completed (rule-suggestion jobs carry stats, rejected_rules, and the stored suggestions; platform-
    build jobs carry build_quality — a customer-safe status (ok/warnings/needs_review) with severity-
    graded checks summarising whether the build produced a usable decision layer — alongside the
    underlying generation_diagnostics detail). Pass include_result=false for a slim status poll that
    omits the result payload; a running symbolic forecast reports its current step and a rising progress
    percentage. Use this to track async operations started by POST /datasets/{id}/clean, POST
    /platforms, POST /domains/{id}/build-ontology, POST /platforms/{id}/prediction-configs/{cid}/train,
    or POST /platforms/{id}/suggest-rules, or POST /domains/{id}/eval-config/suggest.

    Args:
        id (int): Resource ID
        type_ (GetJobTypeType0 | None | Unset): Job type hint. Pass "build" when polling a
            platform build job, "cleaning" when polling a dataset cleaning job. When omitted the
            endpoint searches all tables (generic Job first).
        include_result (bool | Unset): Set false for a slim status poll: the response omits the
            result payload (status, progress and step only). Fetch the full job once on completion.
            Default: True.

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
            type_=type_,
            include_result=include_result,
        )
    ).parsed
