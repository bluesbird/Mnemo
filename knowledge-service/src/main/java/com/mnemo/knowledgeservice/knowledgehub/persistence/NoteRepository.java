package com.mnemo.knowledgeservice.knowledgehub.persistence;

import com.mnemo.knowledgeservice.knowledgehub.domain.Note;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.util.Optional;

public interface NoteRepository extends JpaRepository<Note, Long> {
    java.util.List<Note> findAllByOrderByUpdatedAtDescIdDesc();

    @Query("select n.id as id, n.sourceHash as sourceHash from Note n order by n.id")
    java.util.List<NoteSourceHashView> findAllSourceHashes();

    @Modifying
    @Query(value = "LOCK TABLE note IN EXCLUSIVE MODE", nativeQuery = true)
    void lockForCreation();

    @Transactional
    default Optional<Note> saveBelowLimit(Note note, int limit) {
        // Serialize the count and insert across concurrent requests and service instances.
        lockForCreation();
        return count() >= limit ? Optional.empty() : Optional.of(save(note));
    }

    /**
     * Writes only the summary, and only while the note still has the content that was summarized.
     * Returns 0 when the content changed (or the note was deleted) in the meantime.
     */
    @Transactional
    @Modifying(clearAutomatically = true)
    @Query("""
            update Note n set n.summary = :summary, n.updatedAt = :updatedAt
            where n.id = :id and n.sourceHash = :sourceHash
            """)
    int updateSummaryIfSourceUnchanged(
            @Param("id") Long id,
            @Param("sourceHash") String sourceHash,
            @Param("summary") String summary,
            @Param("updatedAt") LocalDateTime updatedAt
    );
}
