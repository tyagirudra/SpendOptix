(function (root, factory) {
    const api = factory();
    if (typeof module === "object" && module.exports) {
        module.exports = api;
    }
    if (root) {
        root.SpendOptixShortlist = api;
    }
})(typeof globalThis === "object" ? globalThis : null, function () {
    const STORAGE_KEY = "spendoptix.shortlist.v1";
    const validScopes = new Set(["real", "demo"]);

    function recordKey(record, scope) {
        if (!record || typeof record !== "object" || !validScopes.has(scope)) {
            throw new Error("A real or demo inventory record is required.");
        }
        const id = record.source_record_id || record.id;
        if (typeof id !== "string" || !id.trim()) {
            throw new Error("The inventory record has no stable identifier.");
        }
        return `${scope}:${id}`;
    }

    function validateEntry(entry) {
        if (!entry || typeof entry !== "object") {
            throw new Error("The saved shortlist contains an invalid entry.");
        }
        const key = recordKey(entry.record, entry.scope);
        if (key !== entry.key) {
            throw new Error("The saved shortlist contains a mismatched record key.");
        }
        return entry;
    }

    function load(storage) {
        const serialized = storage.getItem(STORAGE_KEY);
        if (serialized == null) {
            return [];
        }
        let entries;
        try {
            entries = JSON.parse(serialized);
        } catch (error) {
            throw new Error("The saved shortlist is not valid JSON.");
        }
        if (!Array.isArray(entries)) {
            throw new Error("The saved shortlist must be a list.");
        }

        const seen = new Set();
        return entries.map(entry => {
            validateEntry(entry);
            if (seen.has(entry.key)) {
                throw new Error("The saved shortlist contains duplicate records.");
            }
            seen.add(entry.key);
            return entry;
        });
    }

    function save(storage, entries) {
        if (!Array.isArray(entries)) {
            throw new Error("The shortlist must be a list.");
        }
        const seen = new Set();
        entries.forEach(entry => {
            validateEntry(entry);
            if (seen.has(entry.key)) {
                throw new Error("The shortlist cannot contain duplicate records.");
            }
            seen.add(entry.key);
        });
        storage.setItem(STORAGE_KEY, JSON.stringify(entries));
    }

    function toggle(entries, record, scope) {
        const key = recordKey(record, scope);
        if (entries.some(entry => entry.key === key)) {
            return entries.filter(entry => entry.key !== key);
        }
        return [
            ...entries,
            {
                key,
                scope,
                record: JSON.parse(JSON.stringify(record)),
            },
        ];
    }

    return {STORAGE_KEY, recordKey, load, save, toggle};
});
