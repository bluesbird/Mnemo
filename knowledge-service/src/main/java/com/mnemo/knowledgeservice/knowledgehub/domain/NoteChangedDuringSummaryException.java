package com.mnemo.knowledgeservice.knowledgehub.domain;

public class NoteChangedDuringSummaryException extends RuntimeException {

    public NoteChangedDuringSummaryException(Long id) {
        super("Note with id " + id + " changed while it was being summarized. Reload it and try again.");
    }
}
