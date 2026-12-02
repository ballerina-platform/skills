Use the `ballerina` skill.

Write a Ballerina program named `level_mapper`. It reads a text file (path given as the only command-line argument)
with one shipment per line in the form `<shipment id>,<service level code>`. Partners send the code in any letter
case (for example `exp`, `STD`, `Eco`). Map each code to our service level `EXPRESS` (code `exp`), `STANDARD` (code
`std`) or `ECONOMY` (code `eco`) and print `<shipment id> <service level>`. A code that is not one of the three is
rejected: print `<shipment id> REJECTED`.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
