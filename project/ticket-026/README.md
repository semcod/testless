# ticket-026: Accept scans of imported tests

- **ID**: ticket-026
- **Status**: DONE
- **Owner**: agent:claude
- **Issue**: https://github.com/semcod/testless/issues/26

`testless scan` discarded a complete, passing run when a module imported its
tests from another file, because pytest's JUnit `file` names the defining file.

- [x] AC-01: Imported tests keep the node id of the module that collected them.
