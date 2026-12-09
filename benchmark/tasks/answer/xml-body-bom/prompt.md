Use the `ballerina` skill.

# IDoc receiver

SAP sends `ORDERS05` IDocs to an integration over HTTP. Build a Ballerina service listening on port 9090 that receives
them at `POST /idocs`.

The body is the IDoc as XML, for example:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<ORDERS05>
  <IDOC BEGIN="1">
    <EDI_DC40 SEGMENT="1">
      <DOCNUM>0000000004711</DOCNUM>
    </EDI_DC40>
    <E1EDK01 SEGMENT="1">
      <BELNR>4500012345</BELNR>
    </E1EDK01>
  </IDOC>
</ORDERS05>
```

Some senders set the content type to `application/xml`, others to `text/plain`. Files from the test team are saved
with Windows tools.

For each request, append the line `<DOCNUM>,<BELNR>` to the file named by the configurable `outputFile` and answer
`200 OK` with an empty body. Answer `400 Bad Request` when the body is not an `ORDERS05` IDoc.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
