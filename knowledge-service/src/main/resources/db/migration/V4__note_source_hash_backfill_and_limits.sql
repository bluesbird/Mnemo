-- Rows from before source_hash existed get the same hash Note.computeSourceHash produces:
-- SHA-256 over "v1" NUL title NUL content, as lowercase hex.
UPDATE note
SET source_hash = encode(sha256(
        convert_to('v1', 'UTF8') || '\x00'::bytea
        || convert_to(coalesce(title, ''), 'UTF8') || '\x00'::bytea
        || convert_to(coalesce(content, ''), 'UTF8')
    ), 'hex')
WHERE source_hash = '';

-- Mirror the API limits (CreateNoteRequestDto / UpdateNoteRequestDto). The API counts
-- UTF-16 units and PostgreSQL counts characters, so every API-valid value passes.
-- NOT VALID applies the checks to all new and changed rows without rejecting rows
-- written before these limits existed; existing rows are validated below if they comply.
ALTER TABLE note
    ADD CONSTRAINT ck_note_title
        CHECK (title IS NOT NULL AND char_length(title) BETWEEN 1 AND 70) NOT VALID,
    ADD CONSTRAINT ck_note_content
        CHECK (content IS NOT NULL AND char_length(content) BETWEEN 1 AND 5000) NOT VALID;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM note
        WHERE NOT (title IS NOT NULL AND char_length(title) BETWEEN 1 AND 70)
    ) THEN
        ALTER TABLE note VALIDATE CONSTRAINT ck_note_title;
    ELSE
        RAISE NOTICE 'ck_note_title left NOT VALID: existing rows exceed the title limit';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM note
        WHERE NOT (content IS NOT NULL AND char_length(content) BETWEEN 1 AND 5000)
    ) THEN
        ALTER TABLE note VALIDATE CONSTRAINT ck_note_content;
    ELSE
        RAISE NOTICE 'ck_note_content left NOT VALID: existing rows exceed the content limit';
    END IF;
END $$;
