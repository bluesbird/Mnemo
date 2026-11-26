package com.mnemo.knowledgeservice.knowledgehub.persistence;

/** Only the columns index reconciliation needs, without loading note content. */
public interface NoteSourceHashView {
    Long getId();

    String getSourceHash();
}
