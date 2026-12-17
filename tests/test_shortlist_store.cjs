const assert = require("node:assert/strict");
const test = require("node:test");
const shortlist = require("../app/static/shortlist_store.js");

function memoryStorage(initialValue = null) {
    let value = initialValue;
    return {
        getItem(key) {
            assert.equal(key, shortlist.STORAGE_KEY);
            return value;
        },
        setItem(key, nextValue) {
            assert.equal(key, shortlist.STORAGE_KEY);
            value = nextValue;
        },
    };
}

test("shortlist records persist across store reloads and deduplicate by mode", () => {
    const storage = memoryStorage();
    const record = {id: "source-001", source_record_id: "source-001"};
    const next = shortlist.toggle([], record, "real");
    shortlist.save(storage, next);

    const reloaded = shortlist.load(storage);
    assert.equal(reloaded.length, 1);
    assert.equal(reloaded[0].key, "real:source-001");
    assert.deepEqual(shortlist.toggle(reloaded, record, "real"), []);
    assert.equal(shortlist.toggle(reloaded, record, "demo").length, 2);
});

test("shortlist surfaces corrupt browser data and invalid entries", () => {
    assert.throws(
        () => shortlist.load(memoryStorage("{")),
        /not valid JSON/,
    );
    assert.throws(
        () => shortlist.save(memoryStorage(), [{key: "bad"}]),
        /invalid entry|inventory record/i,
    );
});
