Use the `ballerina` skill.

# Business partner search terms

Build a Ballerina program named `partner_search_terms` that updates the search term of business partners in an SAP
S/4HANA system. 

## Input

The program takes the path of a CSV file as its only command-line argument. Each line holds a business partner number
and its new search term, with no header line. Example:

```csv
1000017,NORTHWIND
1000018,CONTOSO EU
```

## S/4HANA Business Partner API

The system exposes the Business Partner OData service (`API_BUSINESS_PARTNER`). Its service root URL comes from a
configurable `serviceUrl` (for example `https://my-host/sap/opu/odata/sap/API_BUSINESS_PARTNER`); the user name and
password for basic authentication come from configurables `sapUser` and `sapPassword`.

For each line, first read the business partner with `GET {serviceUrl}/A_BusinessPartner('<number>')`; the answer is
`{"d": {"BusinessPartner": "<number>", "SearchTerm1": "<current search term>", ...}}`. If the current search term
already equals the new one, don't update it. Otherwise send `PATCH {serviceUrl}/A_BusinessPartner('<number>')` with the
JSON body `{"SearchTerm1": "<new search term>"}`. The system answers `204 No Content` when the update is saved.

Reads may be retried when the system answers 502, 503 or 504. Writes must not be retried.

Writes to this API use SAP's standard CSRF token protection.

## Output

For each line print `<number> UPDATED` when the system saved the update, `<number> UNCHANGED` when no update was
needed, otherwise `<number> FAILED <reason>`. Keep
going after a failed line.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
