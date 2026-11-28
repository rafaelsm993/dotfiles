# JAVA_HOME for the Salesforce apex-language-server (Mason JAR)
# Only when mise has a java: an empty JAVA_HOME breaks tools that read it.
if command -q mise
    set -l jh (mise where java 2>/dev/null)
    test -n "$jh"; and set -gx JAVA_HOME $jh
end
