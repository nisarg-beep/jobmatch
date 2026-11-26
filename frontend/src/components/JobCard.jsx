// Renders a single job posting result — used by the direct job-search view
// (results from POST /jobs/search) and can also render fit-check results
// once a resume has been uploaded, via the optional fitResult prop.

import { useState } from "react";
import { checkJobFit } from "../api/client";

export default function JobCard({ job, hasResume }) {
  const [fitResult, setFitResult] = useState(null);
  const [isChecking, setIsChecking] = useState(false);
  const [error, setError] = useState("");

  async function handleCheckFit() {
    setIsChecking(true);
    setError("");

    try {
      const result = await checkJobFit({
        jobId: job.job_id,
        jobTitle: job.title,
        jobCompany: job.company,
        jobDescription: job.snippet,
      });
      setFitResult(result);
    } catch (err) {
      setError(err.response?.data?.detail || "Couldn't check fit for this job.");
    } finally {
      setIsChecking(false);
    }
  }

  const matchPercent = Math.round((job.match_score ?? 0) * 100);

  return (
    <div className="job-card">
      <div className="job-card__header">
        <div>
          <h3 className="job-card__title">{job.title}</h3>
          <p className="job-card__meta">
            {job.company} — {job.location}
          </p>
        </div>
        {job.match_score != null && (
          <span className="job-card__match-badge" title="Retrieval match confidence">
            {matchPercent}% match
          </span>
        )}
      </div>

      <p className="job-card__snippet">{job.snippet}</p>

      <div className="job-card__actions">
        {job.url && (
          <a
            className="job-card__link job-card__link--primary"
            href={job.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            View posting
          </a>
        )}

        {hasResume && !fitResult && (
          <button
            className="job-card__link job-card__link--secondary"
            onClick={handleCheckFit}
            disabled={isChecking}
          >
            {isChecking ? "Checking fit…" : "Check my fit"}
          </button>
        )}
      </div>

      {error && <p className="job-card__error">{error}</p>}

      {fitResult && (
        <div className="job-card__fit-result">
          <div className="job-card__fit-score">
            <span className="job-card__fit-score-number">{fitResult.fit_score}</span>
            <span className="job-card__fit-score-label">/ 100 fit</span>
          </div>

          <p className="job-card__fit-summary">{fitResult.summary}</p>

          {fitResult.missing_skills?.length > 0 && (
            <div className="job-card__gap-list">
              <span className="job-card__gap-label">Missing:</span>
              {fitResult.missing_skills.map((skill) => (
                <span key={skill} className="job-card__gap-tag">
                  {skill}
                </span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}