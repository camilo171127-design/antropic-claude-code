import httpx

from app.config import settings


class SiigoClient:
    """Client for the Siigo REST API.

    Accepts explicit credentials so it can be instantiated per-client.
    """

    def __init__(self, username: str, access_key: str) -> None:
        self._base_url = settings.siigo_api_base_url
        self._username = username
        self._access_key = access_key
        self._token: str | None = None

    async def _authenticate(self) -> str:
        """Authenticate with Siigo and return a Bearer token."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self._base_url}/auth",
                json={
                    "username": self._username,
                    "access_key": self._access_key,
                },
            )
            response.raise_for_status()
            data = response.json()
            self._token = data["access_token"]
            return self._token

    async def _get_headers(self) -> dict[str, str]:
        if not self._token:
            await self._authenticate()
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Partner-Id": "Agente-Facturacion",
        }

    async def _request(
        self, method: str, endpoint: str, json: dict | None = None
    ) -> dict:
        headers = await self._get_headers()
        async with httpx.AsyncClient() as client:
            response = await client.request(
                method,
                f"{self._base_url}{endpoint}",
                headers=headers,
                json=json,
                timeout=30.0,
            )
            # If 401, re-authenticate and retry once
            if response.status_code == 401:
                await self._authenticate()
                headers = await self._get_headers()
                response = await client.request(
                    method,
                    f"{self._base_url}{endpoint}",
                    headers=headers,
                    json=json,
                    timeout=30.0,
                )
            response.raise_for_status()
            return response.json()

    async def create_invoice(self, invoice_data: dict) -> dict:
        """Create a sales invoice in Siigo."""
        return await self._request("POST", "/v1/invoices", json=invoice_data)

    async def get_document_types(self) -> list[dict]:
        """List available document types (to find invoice type ID)."""
        return await self._request("GET", "/v1/document-types?type=FV")

    async def get_customers(self, identification: str | None = None) -> list[dict]:
        """Search customers by identification."""
        endpoint = "/v1/customers"
        if identification:
            endpoint += f"?identification={identification}"
        return await self._request("GET", endpoint)

    async def get_products(self, code: str | None = None) -> list[dict]:
        """Search products by code."""
        endpoint = "/v1/products"
        if code:
            endpoint += f"?code={code}"
        return await self._request("GET", endpoint)

    async def get_payment_types(self) -> list[dict]:
        """List available payment types."""
        return await self._request("GET", "/v1/payment-types?document_type=FV")

    async def get_taxes(self) -> list[dict]:
        """List available taxes."""
        return await self._request("GET", "/v1/taxes")
