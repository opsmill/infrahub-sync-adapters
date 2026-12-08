# Contract: the HTTP client of `infrahub_sync_djangorestapi.http_client`

## Construction

```python
HttpApiClient(
    base_url: str,            # address of the tool plus the API path, for example https://pm.example/api
    auth_method: str,         # token | x-auth-token | api-key | key | basic | none
    *,
    api_token: str | None = None,
    username: str | None = None,
    password: str | None = None,
    timeout: float | None = 30,
    verify: bool | None = True,
    session: requests.Session | None = None,   # tests pass a fake with .request(method, url, **kwargs)
    sleep: Callable[[float], None] = time.sleep,
)
```

An authentication method that needs a value it was not given raises `ValueError` with a fixed message.

| Method | Header |
|---|---|
| `token` | `Authorization: Token <token>` |
| `x-auth-token` | `X-Auth-Token: <token>` |
| `api-key` | `Authorization: Api-Key <token>` |
| `key` | `Authorization: Key <token>` |
| `basic` | HTTP basic authentication |
| `none` | none |

## Methods

| Method | Request | Returns |
|---|---|---|
| `get(path, params=None)` | GET `base_url/path` | the decoded JSON |
| `list_all(path, params=None, results_key="results")` | GET, then each `next` page | the list of every record under `results_key` |
| `post(path, body)` | POST with a JSON body | the decoded JSON |
| `patch(path, body)` | PATCH with a JSON body | the decoded JSON |

## Rules

- A `next` address is rebuilt on the configured scheme, host and port, with its own path and query. When its path
  lacks the path prefix of the base address (a proxy below `/pm`), the prefix is put back.
- `verify` is a boolean or the path of a CA bundle.
- A list read raises `ValueError` with a fixed message after 10 000 pages or when a `next` address repeats.
- A 429 is retried at most 3 times; the delay is `Retry-After` in seconds capped at 60, else 1 second.
- Any status of 400 or more, after the retries, raises `requests.HTTPError` from `raise_for_status()`.
- A transport failure raises the `requests` exception unchanged.
- A GET answer that is not JSON raises `ValueError("The answer of the API is not JSON.")`; a POST or PATCH answer that
  is not JSON raises `requests.HTTPError` with that message and the response (critique E5).
- No message of the client holds a token, a header, a body or an address.
