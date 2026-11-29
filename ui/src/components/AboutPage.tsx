export function AboutPage() {
  return (
    <div className="about-view">
      <article className="about-page">
        <h1>About Mnemo</h1>
        <p className="about-lead">
          Mnemo is a personal knowledge hub for storing notes, generating AI
          summaries, and finding grounded answers from your own content.
        </p>

        <section aria-labelledby="about-privacy-title">
          <h2 id="about-privacy-title">Privacy</h2>
          <p>
            This is a public, shared demo. Anyone can read, edit or delete its
            notes. Do not enter personal, confidential or sensitive information.
            Notes, summaries and search-index entries remain on the server until
            deleted or reset.
          </p>
          <p>
            The server processes IP addresses, request paths and timestamps to
            deliver the app, apply rate limits and diagnose problems.
          </p>
          <p>
            Chat history stays in your browser&apos;s session storage and is sent
            with chat requests. Relevant note excerpts and content you summarize
            are sent to GroqCloud. Search embeddings run locally on the server
            using Ollama and Chroma. The app uses no advertising trackers.
          </p>
          <p>
            Visits are counted with Umami, hosted on the same server. It sets no
            cookies and stores nothing in your browser. It does not store your IP
            address: it recognises returning visitors by a secret-salted hash of
            your IP address and browser details. With that hash it stores the
            approximate location derived from the IP address (country, region,
            city), browser, operating system, device type, screen size, language,
            the pages viewed and the referring site. Browsers that send Do Not
            Track are not counted.
          </p>
          <p>
            Groq may temporarily log inference data and retains usage metadata.
            Zero Data Retention is disabled for this deployment. See{" "}
            <a href="https://console.groq.com/docs/your-data">
              Groq&apos;s data information
            </a>.
          </p>
          <p>
            For privacy requests or your applicable data-protection rights,
            contact the operator below.
          </p>
        </section>

        <section aria-labelledby="about-imprint-title">
          <h2 id="about-imprint-title">Imprint</h2>
          <p>
            <strong>Operator and privacy contact:</strong> Lorenz Moser
            <br />
            <a href="mailto:lorenz.moser.bw@gmail.com">
              lorenz.moser.bw@gmail.com
            </a>
          </p>
          <p>Hosting is provided by Contabo.</p>
        </section>
      </article>
    </div>
  );
}
