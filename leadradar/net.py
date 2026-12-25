import httpx
import requests

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def fetch(url: str, timeout: int = 15, headers: dict = None) -> str:
    req_headers = {**DEFAULT_HEADERS, **(headers or {})}
    resp = requests.get(url, headers=req_headers, timeout=timeout)
    resp.raise_for_status()
    return resp.text

def get(url: str, timeout: int = 15, headers: dict = None):
    req_headers = {**DEFAULT_HEADERS, **(headers or {})}
    return requests.get(url, headers=req_headers, timeout=timeout)

async def async_fetch(url: str, timeout: int = 15, headers: dict = None) -> str:
    req_headers = {**DEFAULT_HEADERS, **(headers or {})}
    async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
        resp = await client.get(url, headers=req_headers)
        resp.raise_for_status()
        return resp.text
