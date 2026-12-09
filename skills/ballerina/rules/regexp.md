# Regular Expression Rules

Read when matching, extracting, replacing or splitting text with a regular expression.

Write a pattern as a `re` template. `regexp:fromString` builds one from a string at run time and returns an error for
an invalid pattern. `string:RegExp` needs no import; `regexp:Span`, `regexp:Groups` and `regexp:fromString` need
`import ballerina/lang.regexp;`.

```ballerina
string:RegExp digits = re `[0-9]+`;
string:RegExp pattern = check regexp:fromString(userPattern);

regexp:Span? first = digits.find("Hello123");  // first.substring() is "123"; () when nothing matches
regexp:Span[] all = digits.findAll("a1b22c3");  // "1", "22", "3"
boolean valid = digits.isFullMatch("123");      // the whole string must match
string once = digits.replace("a1b2", "X");      // "aXb2"
string every = digits.replaceAll("a1b2", "X");  // "aXbX"
string[] parts = re `,\s*`.split("a, b,c");     // ["a", "b", "c"]

// The replacement string is literal text: "$1" stays "$1". To use the match, pass an isolated function.
string tagged = digits.replaceAll("a1b22",
        isolated function(regexp:Groups g) returns string => "<" + g[0].substring() + ">"); // "a<1>b<22>"

// Capture groups: groups[0] is the whole match, groups[1] the first group.
regexp:Groups? groups = re `([a-z]+)([0-9]+)`.findGroups("abc123");
if groups is regexp:Groups {
    string whole = groups[0].substring();       // "abc123"
    regexp:Span? letters = groups[1];           // "abc"
}
```

As of 2201.14, a group that takes no part in the match is left out of `Groups`, so later groups shift down and the
tuple is shorter (`([a-z]+)([0-9]+)?` on `"abc"` gives two entries, and `groups[2]` panics). When reading groups by
index, avoid optional (`?`) and alternative (`|`) groups, or check `groups.length()` first.
