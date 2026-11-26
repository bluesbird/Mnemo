package com.mnemo.knowledgeservice.knowledgehub.domain;

public class NoteLimitReachedException extends RuntimeException {

    private final int limit;

    public NoteLimitReachedException(int limit) {
        super("The " + limit + "-note limit has been reached. Delete a note before adding another.");
        this.limit = limit;
    }

    public int getLimit() {
        return limit;
    }
}
