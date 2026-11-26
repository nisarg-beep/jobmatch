// Resume upload component — lets the user upload a PDF/DOCX resume, shows
// upload progress, and displays the parsed profile (skills, experience,
// seniority) once the backend finishes processing it.
//
// The profile is stored server-side against the user's account, so it
// survives page reloads and can be restored on a different device. This
// component receives that restored profile via `initialProfile` and shows it
// immediately, without the user re-uploading anything.

import { useEffect, useRef, useState } from "react";
import { deleteMyResume, uploadResume } from "../api/client";

const ACCEPTED_TYPES = [".pdf", ".docx"];

export default function ResumeUpload({ initialProfile, onParsed, onDeleted }) {
  const [status, setStatus] = useState("idle"); // idle | uploading | success | error
  const [errorMessage, setErrorMessage] = useState("");
  const [profile, setProfile] = useState(initialProfile || null);
  const [fileName, setFileName] = useState(initialProfile?.filename || "");
  const [collapsed, setCollapsed] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const fileInputRef = useRef(null);

  // Keep in sync when the parent refreshes the stored profile (e.g. after
  // logging in on a new device, or after an upload elsewhere).
  useEffect(() => {
    if (initialProfile) {
      setProfile(initialProfile);
      setFileName(initialProfile.filename || "");
      setStatus("success");
    } else if (!profile) {
      setStatus("idle");
      setFileName("");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialProfile]);

  async function handleFileChange(event) {
    const file = event.target.files?.[0];
    if (!file) return;

    const extension = "." + file.name.split(".").pop().toLowerCase();
    if (!ACCEPTED_TYPES.includes(extension)) {
      setStatus("error");
      setErrorMessage(`Unsupported file type "${extension}". Upload a .pdf or .docx file.`);
      return;
    }

    setFileName(file.name);
    setStatus("uploading");
    setErrorMessage("");

    try {
      const result = await uploadResume(file);
      setProfile(result);
      setStatus("success");
      onParsed?.(result); // notify parent (e.g. App.jsx) so other components can use it
    } catch (err) {
      setStatus("error");
      setErrorMessage(
        err.response?.data?.detail || "Something went wrong while processing your resume."
      );
    }
  }

  function handleChooseFile() {
    fileInputRef.current?.click();
  }

  async function handleDelete() {
    if (isDeleting) return;

    setIsDeleting(true);
    try {
      await deleteMyResume();
      setProfile(null);
      setFileName("");
      setStatus("idle");
      onDeleted?.();
    } catch (err) {
      setErrorMessage(
        err.response?.data?.detail || "Couldn't remove the stored resume. Try again."
      );
    } finally {
      setIsDeleting(false);
    }
  }

  return (
    <div className="resume-upload">
      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,.docx"
        onChange={handleFileChange}
        style={{ display: "none" }}
      />

      {status === "idle" && (
        <>
          <button className="resume-upload__button" onClick={handleChooseFile}>
            Upload your resume
          </button>
          <p className="resume-upload__hint">
            We remember it on your account, so the chatbot can tailor every answer to you.
          </p>
        </>
      )}

      {status === "uploading" && (
        <div className="resume-upload__status">
          <span className="resume-upload__spinner" aria-hidden="true" />
          Reading {fileName}…
        </div>
      )}

      {status === "error" && (
        <div className="resume-upload__error">
          <p>{errorMessage}</p>
          <button className="resume-upload__button resume-upload__button--secondary" onClick={handleChooseFile}>
            Try a different file
          </button>
        </div>
      )}

      {status === "success" && profile && (
        <div className={`resume-upload__result ${collapsed ? "resume-upload__result--collapsed" : ""}`}>
          <div className="resume-upload__result-header">
            <span className="resume-upload__filename">{fileName}</span>
            <div className="resume-upload__header-actions">
              <button
                className="resume-upload__link-button"
                onClick={() => setCollapsed((c) => !c)}
                aria-label={collapsed ? "Expand profile" : "Minimize profile"}
              >
                {collapsed ? "▸" : "▾"}
              </button>
              <button className="resume-upload__link-button" onClick={handleChooseFile}>
                Replace
              </button>
              <button
                className="resume-upload__link-button resume-upload__link-button--danger"
                onClick={handleDelete}
                disabled={isDeleting}
              >
                {isDeleting ? "Removing…" : "Remove"}
              </button>
            </div>
          </div>

          {!collapsed && (
            <div className="resume-upload__result-body">
              <dl className="resume-upload__facts">
                <div>
                  <dt>Seniority</dt>
                  <dd>{profile.seniority_level}</dd>
                </div>
                <div>
                  <dt>Experience</dt>
                  <dd>{profile.years_experience != null ? `${profile.years_experience} yrs` : "Not specified"}</dd>
                </div>
              </dl>

              {profile.skills?.length > 0 && (
                <div className="resume-upload__tags">
                  {profile.skills.map((skill) => (
                    <span key={skill} className="resume-upload__tag">
                      {skill}
                    </span>
                  ))}
                </div>
              )}

              <p className="resume-upload__saved">
                Saved to your account — the chatbot uses this on every message.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
