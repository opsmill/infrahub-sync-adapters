A many-peer field that a tool answers as a list of ids, instead of a list of nested objects, is now read as a list of peer ids. Before, the read failed with `'int' object has no attribute 'get'`.
