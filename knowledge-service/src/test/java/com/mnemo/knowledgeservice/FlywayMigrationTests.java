package com.mnemo.knowledgeservice;

import com.mnemo.knowledgeservice.knowledgehub.domain.Note;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.core.env.Environment;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.jdbc.datasource.init.ScriptUtils;
import org.springframework.orm.jpa.LocalContainerEntityManagerFactoryBean;
import org.springframework.orm.jpa.vendor.HibernateJpaVendorAdapter;

import javax.sql.DataSource;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.Map;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

@SpringBootTest(properties = "app.events.outbox.enabled=false")
class FlywayMigrationTests {

    @Autowired
    private Environment environment;

    @Test
    void freshSchemaMigratesValidatesAndCanBeStartedAgain() throws SQLException {
        String schema = createSchema();
        try {
            Flyway flyway = flywayFor(schema, false);

            assertEquals(4, flyway.migrate().migrationsExecuted);
            assertEquals(0, flyway.migrate().migrationsExecuted);
            assertEquals("SQL", historyType(schema));
            assertEquals(1, validatedConstraints(schema, "ck_note_title"));
            assertEquals(1, validatedConstraints(schema, "ck_note_content"));
            assertHibernateValidates(schema);
        } finally {
            dropSchema(schema);
        }
    }

    @Test
    void explicitlyBaselinedLegacySchemaKeepsNotesAndSummariesButRemovesTags() throws Exception {
        String schema = createSchema();
        try {
            try (Connection connection = schemaDataSource().getConnection()) {
                connection.setSchema(schema);
                ScriptUtils.executeSqlScript(connection, new ClassPathResource("db/legacy-schema.sql"));
                executePreflight(connection);
            }

            Flyway flyway = flywayFor(schema, true);
            assertEquals(3, flyway.migrate().migrationsExecuted);
            assertEquals("BASELINE", historyType(schema));
            assertEquals(1, scalar("SELECT count(*) FROM " + schema + ".note "
                    + "WHERE title = 'Legacy note' AND content = 'Keep this content' "
                    + "AND summary = 'Keep this summary' AND source_hash = 'legacy-hash'"));
            assertEquals(0, scalar("SELECT count(*) FROM information_schema.tables "
                    + "WHERE table_schema = '" + schema + "' AND table_name IN ('tag', 'note_tags')"));
            assertEquals(0, flyway.migrate().migrationsExecuted);
            assertHibernateValidates(schema);
        } finally {
            dropSchema(schema);
        }
    }

    @Test
    void legacyPreflightRejectsAnUnrecognizedSchema() throws Exception {
        String schema = createSchema();
        try {
            try (Connection connection = schemaDataSource().getConnection();
                 var statement = connection.createStatement()) {
                connection.setSchema(schema);
                statement.execute("CREATE TABLE unrelated_table (id BIGINT PRIMARY KEY)");
                assertThrows(SQLException.class, () -> executePreflight(connection));
            }
        } finally {
            dropSchema(schema);
        }
    }

    @Test
    void sourceHashBackfillMatchesTheApplicationAndLimitsApplyToNewRows() throws Exception {
        String schema = createSchema();
        try {
            flywayTo(schema, "3").migrate();
            // Non-ASCII title and a newline in the content exercise the UTF-8 encoding.
            String title = "Héllo 🐦";
            String content = "Line one\nLine two";
            String insert = "INSERT INTO " + schema + ".note (title, content, source_hash) VALUES ";
            execute(insert + "('" + title + "', E'Line one\\nLine two', '')");
            // Written before the limits existed: must not make the migration fail.
            execute(insert + "('" + "t".repeat(71) + "', 'Legacy content', 'legacy-hash')");

            assertEquals(1, flywayFor(schema, false).migrate().migrationsExecuted);

            String expectedHash = new Note(title, content).getSourceHash();
            assertEquals(1, scalar("SELECT count(*) FROM " + schema + ".note WHERE source_hash = '"
                    + expectedHash + "'"));
            assertEquals(1, scalar("SELECT count(*) FROM " + schema
                    + ".note WHERE source_hash = 'legacy-hash'"));
            // The over-long legacy title keeps the title check NOT VALID; content is fully validated.
            assertEquals(0, validatedConstraints(schema, "ck_note_title"));
            assertEquals(1, validatedConstraints(schema, "ck_note_content"));

            assertThrows(SQLException.class, () -> execute(insert + "('" + "t".repeat(71) + "', 'c', 'h')"));
            assertThrows(SQLException.class, () -> execute(insert + "('', 'c', 'h')"));
            assertThrows(SQLException.class, () -> execute(insert + "(NULL, 'c', 'h')"));
            assertThrows(SQLException.class, () -> execute(insert + "('t', NULL, 'h')"));
            assertThrows(SQLException.class, () -> execute(insert + "('t', '" + "c".repeat(5001) + "', 'h')"));
            execute(insert + "('" + "t".repeat(70) + "', '" + "c".repeat(5000) + "', 'h')");
            assertHibernateValidates(schema);
        } finally {
            dropSchema(schema);
        }
    }

    private Flyway flywayTo(String schema, String targetVersion) {
        return Flyway.configure()
                .dataSource(schemaDataSource())
                .locations("classpath:db/migration")
                .schemas(schema)
                .defaultSchema(schema)
                .target(targetVersion)
                .load();
    }

    private void execute(String sql) throws SQLException {
        try (Connection connection = schemaDataSource().getConnection();
             var statement = connection.createStatement()) {
            statement.execute(sql);
        }
    }

    private int validatedConstraints(String schema, String name) throws SQLException {
        return scalar("SELECT count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace "
                + "WHERE n.nspname = '" + schema + "' AND c.conname = '" + name + "' AND c.convalidated");
    }

    private void executePreflight(Connection connection) throws Exception {
        try (var statement = connection.createStatement()) {
            statement.execute(Files.readString(Path.of("docs/legacy-schema-preflight.sql")));
        }
    }

    private Flyway flywayFor(String schema, boolean baselineOnMigrate) {
        return Flyway.configure()
                .dataSource(schemaDataSource())
                .locations("classpath:db/migration")
                .schemas(schema)
                .defaultSchema(schema)
                .baselineOnMigrate(baselineOnMigrate)
                .baselineVersion("1")
                .load();
    }

    private String createSchema() throws SQLException {
        String schema = "phase11_" + UUID.randomUUID().toString().replace("-", "");
        try (Connection connection = schemaDataSource().getConnection();
             var statement = connection.createStatement()) {
            statement.execute("CREATE SCHEMA " + schema);
        }
        return schema;
    }

    private void dropSchema(String schema) throws SQLException {
        try (Connection connection = schemaDataSource().getConnection();
             var statement = connection.createStatement()) {
            statement.execute("DROP SCHEMA " + schema + " CASCADE");
        }
    }

    private String historyType(String schema) throws SQLException {
        try (Connection connection = schemaDataSource().getConnection();
             var statement = connection.createStatement();
             var result = statement.executeQuery(
                     "SELECT type FROM " + schema + ".flyway_schema_history ORDER BY installed_rank LIMIT 1")) {
            if (!result.next()) {
                throw new AssertionError("Flyway schema history has no applied version");
            }
            return result.getString(1);
        }
    }

    private int scalar(String sql) throws SQLException {
        try (Connection connection = schemaDataSource().getConnection();
             var statement = connection.createStatement();
             var result = statement.executeQuery(sql)) {
            if (!result.next()) {
                throw new AssertionError("Query returned no rows: " + sql);
            }
            return result.getInt(1);
        }
    }

    private void assertHibernateValidates(String schema) {
        var validator = new LocalContainerEntityManagerFactoryBean();
        validator.setDataSource(schemaDataSource());
        validator.setPackagesToScan("com.mnemo.knowledgeservice.knowledgehub.domain");
        validator.setJpaVendorAdapter(new HibernateJpaVendorAdapter());
        validator.setJpaPropertyMap(Map.of(
                "hibernate.hbm2ddl.auto", "validate",
                "hibernate.default_schema", schema,
                "hibernate.physical_naming_strategy",
                "org.hibernate.boot.model.naming.CamelCaseToUnderscoresNamingStrategy"
        ));
        try {
            validator.afterPropertiesSet();
        } finally {
            validator.destroy();
        }
    }

    private DataSource schemaDataSource() {
        var source = new DriverManagerDataSource();
        source.setDriverClassName(environment.getRequiredProperty("spring.datasource.driver-class-name"));
        source.setUrl(environment.getRequiredProperty("spring.datasource.url"));
        source.setUsername(environment.getRequiredProperty("spring.datasource.username"));
        source.setPassword(environment.getRequiredProperty("spring.datasource.password"));
        return source;
    }
}
