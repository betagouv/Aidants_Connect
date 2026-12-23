import logging
from enum import Enum
from typing import List, Optional, Tuple, Union

from django.conf import settings

import requests as python_request
from pydantic import BaseModel, field_validator
from requests.exceptions import RequestException

logger = logging.getLogger()

# (connect, read) timeout in seconds for calls to the adresse.data.gouv.fr API,
# so a slow or unavailable remote service cannot hold a worker indefinitely.
API_TIMEOUT = (2, 5)


class AddressType(Enum):
    HOUSENUMBER = "housenumber"
    STREET = "street"
    LOCALITY = "locality"
    MUNICIPALITY = "municipality"

    @classmethod
    def values(cls) -> List[str]:
        return [item.value for item in cls]


class Context(BaseModel):
    department_number: str
    department_name: str
    region: str


class Address(BaseModel):
    id: str
    name: str
    label: str
    score: float
    postcode: str
    city: str
    citycode: str
    context: Context
    type: AddressType

    @field_validator("context", mode="before")
    @classmethod
    def parse_context(cls, value: Union[str, dict]):
        if isinstance(value, str):
            department_number, department_name, *region = value.split(",")
            region = region[0] if len(region) == 1 else department_name
        else:
            department_number, department_name, region = (
                value["department_number"],
                value["department_name"],
                value["region"],
            )
        return Context(
            department_number=department_number.strip(),
            department_name=department_name.strip(),
            region=region.strip(),
        )


def search_adresses(query_string: str) -> List[Address]:
    """
    Takes an address manually provided by a user and searches on government API
    for data on this address.

    The API used is documented on https://adresse.data.gouv.fr/api-doc/adresse
    """
    if settings.GOUV_ADDRESS_SEARCH_API_DISABLED:
        return []

    try:
        response = python_request.get(
            settings.GOUV_ADDRESS_SEARCH_API_BASE_URL,
            params={"q": query_string},
            headers={"Accept": "application/json"},
            timeout=API_TIMEOUT,
        )
        response.raise_for_status()
        result = response.json()
    except RequestException as e:
        logger.warning("Address API did not respond correctly", exc_info=e)
        return []

    # The API returns a GeoJSON object. We proces it to only
    # extract relevent information in `result.properties[i].features`
    return [Address(**item["properties"]) for item in result["features"]]


def geocode_adresse(query_string: str) -> Optional[Tuple[float, float]]:
    """
    Geocodes an address using the government's address API.

    :return: the (latitude, longitude) pair for the first result,
    or `None` if the address could not be geocoded.
    """
    result = geocode_adresse_complete(query_string)
    if result is None:
        return None
    return result["latitude"], result["longitude"]


def geocode_adresse_complete(query_string: str) -> Optional[dict]:
    """
    Geocodes an address using the government's address API and returns
    the full structured data for the first result.

    :return: a dict with `latitude`, `longitude`, `adresse_voie`,
    `code_postal`, `commune`, `code_insee`, `ban_id`, `ban_label`,
    `ban_score`, or `None` if the address could not be geocoded.
    """
    if settings.GOUV_ADDRESS_SEARCH_API_DISABLED:
        return None

    try:
        response = python_request.get(
            settings.GOUV_ADDRESS_SEARCH_API_BASE_URL,
            params={"q": query_string, "limit": 1},
            headers={"Accept": "application/json"},
            timeout=API_TIMEOUT,
        )
        response.raise_for_status()
        result = response.json()
    except RequestException as e:
        logger.warning("Address API did not respond correctly", exc_info=e)
        return None

    features = result.get("features") or []
    if not features:
        return None

    feature = features[0]
    props = feature.get("properties") or {}

    # GeoJSON coordinates are stored as [longitude, latitude]
    longitude, latitude = feature["geometry"]["coordinates"][:2]

    return {
        "latitude": latitude,
        "longitude": longitude,
        "adresse_voie": props.get("name") or "",
        "code_postal": props.get("postcode") or "",
        "commune": props.get("city") or "",
        "code_insee": props.get("citycode") or "",
        "ban_id": props.get("id") or "",
        "ban_label": props.get("label") or "",
        "ban_score": props.get("score"),
    }
