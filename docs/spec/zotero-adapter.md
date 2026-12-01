# Zotero adapter (REF, WG): interface and recording format

Written for increment Z. It fixes the names the tests use; the behaviour is in `21-architecture.md` 3.5 and 3.14, `10-srs.md` KH-55, KH-62 and KH-41 as amended, and the ingestion chain's library step.

## Reading: `ZoteroSource`

```python
from knowledgeharness.refsource import ZoteroSource
from knowledgeharness.refsource.zotero_http import LiveZoteroTransport

source = ZoteroSource(
    "groups/30",  # or "users/<id>"
    LiveZoteroTransport(),  # tests pass ReplayZoteroTransport(recordings) or a stub
    api_key=None,  # a read-only key (D32); sent as a header, never in a URL
    collection=None,  # a collection key limits list_items and get to that collection
    page_size=100,
)
```

It is a `ReferenceSource` (the port's three operations, no write) and passes the port's contract tests.

| Port field | Zotero field |
| :-- | :-- |
| `key` | `citationKey`, else a `Citation Key:` line in `extra`, else the Zotero item key |
| `item_type` | `journalArticle` article, `book` book, `bookSection` chapter, `report` report, anything else `other` |
| `authors` | creators of type `author`; a single-field name is one family name; the single-field names `et al.`, `et al` and `others` set `et_al` and are not authors |
| `year` | the first four-digit number in `date`, else the API's `parsedDate` |
| `container` | the first non-empty of `publicationTitle`, `bookTitle`, `proceedingsTitle`, `websiteTitle`, `blogTitle`, `encyclopediaTitle`, `dictionaryTitle` |
| `doi` | `DOI`, else a `DOI:` line in `extra`; normalised |
| `publisher` | `publisher`, `institution` or `university` |
| `pages` | `pages` with dashes as `-` |
| `isbn` | the first ISBN listed |

- Attachments, notes, annotations and trashed items are not references.
- `get` takes a Zotero key (eight characters, one request), a citation key or a DOI (both from the complete listing, loaded once per source).
- `locate` gives the path of a `linked_file` child (a PDF first); a stored file or a web link gives no file. `text` is always `None` here: the page-text sidecar belongs to the holdings index (increment I1).
- A listing that returns fewer items than the library's `total-results` is an error. A private library, HTTP 429 or 5xx after the retry bound, an empty body, a missing recording and a dead network are errors with the cause; none is an empty list.
- One request at a time (a lock), a 0.25 s gap, `Retry-After` and `Backoff` honoured up to 20 s, at most four attempts for a read.

## Writing: `ZoteroConnector`

Handed to `WriteGate.start` as the `ref` connector and to nothing else; the gate gives callers a guarded handle on which each write needs a plan token. Not exported from `knowledgeharness.refsource`.

| Gate operation | Connector method | Zotero request |
| :-- | :-- | :-- |
| `ref.create_item` | `create_item(item=)` | `POST /items` `[item]` with a fresh `Zotero-Write-Token` |
| `ref.attach_linked_file` | `attach_linked_file(key=, path=)` | `POST /items` one `attachment` child, `linkMode` `linked_file` |
| `ref.add_to_collection` | `add_to_collection(key=, collection=)` | `PATCH /items/<key>` `{"collections": [...]}` with `If-Unmodified-Since-Version` |
| `ref.trash_item` | `trash_item(key=)` | `PATCH /items/<key>` `{"deleted": 1}` with `If-Unmodified-Since-Version` |

Reads the gate passes through without a token: `get_item`, `list_items`, `list_collections`. `get_item` returns Zotero's own field names as one flat record, with `deleted` as a bool and `linked_files` (the paths of linked-file children), which is what the gate's read-back compares.

Refused by the connector before any request:
- `create_item`: no `itemType`; a standalone attachment, note or annotation; `key`, `version`, `deleted`, `parentItem`, `dateAdded` or `dateModified`; a `collections` entry that is not a collection key.
- `attach_linked_file`: a path that is not absolute (a drive, a UNC share or a leading slash), is 255 characters or longer, holds a character that is illegal in a file name, or has a `..` segment; a parent that is missing, trashed, or itself an attachment or note.
- `add_to_collection`: a `collection` that is a name and not an eight-character key; a collection or item that does not exist.
- A write that is already true (a collection the item is in, an item already in the trash, a path already attached) sends nothing.

A write is sent once. HTTP 412 is `ZoteroConflict`; any other non-2xx status, a `failed` section in a 200 answer, or a dead network is `ZoteroWriteError`. Messages never hold the key or a response body.

There is no delete. The client sends GET, POST and PATCH only; any other method is refused before a request is made, by the client and again by the live transport. The connector's manifest (`ZOTERO_OPERATIONS`) is what the profile pins by digest.

`token_scopes()` reads `/keys/current` and reports `library.read` and `library.write` for the one library, and a name for anything wider (`user-library.read`, `user-library.write`, `files`, `notes`, `all-groups.read`, `other-groups.write`, `groups.read` and so on); the gate refuses to start on a key wider than the profile allows. With no key it reports `library.read` and makes no request.

## Recordings

`fixtures/zotero-01/input/recordings/api.zotero.org/<sha256 of the URL>.json`, one file per request:

```json
{"url": "...", "status": 200, "headers": {"content-type": "...", "total-results": "11"},
 "recorded_at": "...", "redacted": ["abstractNote", "createdByUser", "lastModifiedByUser"], "body": "..."}
```

Only the response headers the adapter reads are kept; no request header is stored. Only HTTP 200 JSON and 404 with a body are recorded. Member names and publishers' abstracts are removed from the body before it is stored. `fixtures/_build/record_zotero.py` makes the recordings; it reuses existing files and never overwrites one.
