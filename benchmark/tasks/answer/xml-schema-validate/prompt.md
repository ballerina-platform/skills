Use the `ballerina` skill.

# Order validation

Partners send purchase orders as XML. Their schema is `schemas/order.xsd` in the project:

```xml
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
  <xs:element name="PurchaseOrder"><xs:complexType><xs:sequence>
    <xs:element name="orderId" type="xs:string"/>
    <xs:element name="buyer" type="xs:string"/>
    <xs:element name="comment" type="xs:string"/>
  </xs:sequence></xs:complexType></xs:element>
</xs:schema>
```

Build a Ballerina program named `order_check` that reads one order file (path as the only argument), prints
`VALID <orderId>` when the document conforms to the schema, and `INVALID <reason>` otherwise.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create or change (`Ballerina.toml`, `main.bal`, …), each as a fenced code block preceded by its path.
