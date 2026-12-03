export function initialiseHistory({ provider, getConversationId, setConversationId, clearConversationDisplay, refreshTranscript }) {
  const viewLogButton = document.getElementById("view-log-button");
  const logDrawer = document.getElementById("log-drawer");
  const logBackdrop = document.getElementById("log-backdrop");
  const logContent = document.getElementById("log-content");
  const appShell = document.getElementById("app-shell");
  const drawerCloseButtons = document.querySelectorAll(".close-log-button");
  const archivesModal = document.getElementById("archives-modal");
  const archivesBackdrop = document.getElementById("archives-backdrop");
  const archiveList = document.getElementById("archive-list");
  const archiveCount = document.getElementById("archive-file-count");

  function openLogDrawer() {
    logDrawer.inert = false;
    logDrawer.setAttribute("aria-hidden", "false");
    logDrawer.classList.add("is-open");
    viewLogButton.setAttribute("aria-expanded", "true");
    logBackdrop.classList.add("is-visible");
    logBackdrop.setAttribute("aria-hidden", "false");
    document.body.classList.add("drawer-open");
    appShell.inert = true;
    drawerCloseButtons[0]?.focus();
  }

  function closeLogDrawer() {
    if (!logDrawer.classList.contains("is-open")) return;
    logDrawer.classList.remove("is-open");
    viewLogButton.setAttribute("aria-expanded", "false");
    logDrawer.setAttribute("aria-hidden", "true");
    logDrawer.inert = true;
    logBackdrop.classList.remove("is-visible");
    logBackdrop.setAttribute("aria-hidden", "true");
    document.body.classList.remove("drawer-open");
    appShell.inert = false;
    viewLogButton.focus({ preventScroll: true });
  }

  viewLogButton.addEventListener("click", async () => {
    openLogDrawer();
    logContent.textContent = "Retrieving conversation...";
    const conversationId = getConversationId();
    if (!conversationId) {
      logContent.textContent = "No current conversation.";
      return;
    }
    try {
      logContent.textContent = await provider.getTranscript(conversationId);
    } catch (error) {
      console.error("Error retrieving conversation:", error);
      logContent.textContent = `Unable to retrieve conversation.\n\n${error.message}`;
    }
  });

  drawerCloseButtons.forEach((button) => button.addEventListener("click", closeLogDrawer));
  logBackdrop.addEventListener("click", closeLogDrawer);

  document.querySelectorAll(".archive-log-button").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        const data = await provider.archiveConversation(getConversationId());
        setConversationId(data.conversation_id);
        clearConversationDisplay();
        closeLogDrawer();
        window.alert(data.message);
      } catch (error) {
        console.error("Error archiving conversation:", error);
        window.alert(error.message);
      }
    });
  });

  document.querySelectorAll(".delete-log-button").forEach((button) => {
    button.addEventListener("click", async () => {
      if (!window.confirm("Permanently delete this conversation and all its messages?")) return;
      try {
        const data = await provider.deleteConversation(getConversationId());
        setConversationId(data.conversation_id);
        clearConversationDisplay();
        closeLogDrawer();
        window.alert(data.message);
      } catch (error) {
        console.error("Error deleting conversation:", error);
        window.alert(error.message);
      }
    });
  });

  function openArchivesModal() {
    archivesModal.style.display = "flex";
    archivesModal.setAttribute("aria-hidden", "false");
    archivesBackdrop.style.display = "block";
    archivesBackdrop.setAttribute("aria-hidden", "false");
    if (logDrawer.classList.contains("is-open")) logDrawer.inert = true;
    archivesModal.querySelector(".close-archives-button")?.focus();
  }

  function closeArchivesModal() {
    archivesModal.style.display = "none";
    archivesModal.setAttribute("aria-hidden", "true");
    archivesBackdrop.style.display = "none";
    archivesBackdrop.setAttribute("aria-hidden", "true");
    const archivesButton = document.querySelector(".archives-log-button");
    if (logDrawer.classList.contains("is-open")) {
      logDrawer.inert = false;
      archivesButton?.focus();
    }
  }

  document.querySelectorAll(".archives-log-button").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        const archives = await provider.listArchives();
        archiveList.replaceChildren();
        archiveCount.textContent = `Select an archive to restore. Total archives: ${archives.length}`;

        if (archives.length === 0) {
          const noItem = document.createElement("li");
          noItem.className = "archive-empty";
          noItem.textContent = "No archives found.";
          archiveList.appendChild(noItem);
        } else {
          archives.forEach((archive) => {
            const item = document.createElement("li");
            const restoreButton = document.createElement("button");
            const title = document.createElement("span");
            const date = document.createElement("span");
            restoreButton.type = "button";
            restoreButton.className = "archive-item";
            title.textContent = `${archive.title} (#${archive.id})`;
            date.className = "archive-item__date";
            date.textContent = archive.archived_at || "ARCHIVED";
            restoreButton.append(title, date);
            restoreButton.addEventListener("click", async () => {
              try {
                const data = await provider.restoreArchive(archive.id);
                setConversationId(data.conversation_id);
                await refreshTranscript();
                closeArchivesModal();
                closeLogDrawer();
                window.alert(data.message);
              } catch (error) {
                console.error("Error restoring conversation:", error);
                window.alert(error.message);
              }
            });
            item.appendChild(restoreButton);
            archiveList.appendChild(item);
          });
        }
        openArchivesModal();
      } catch (error) {
        console.error("Error fetching archives:", error);
        window.alert(error.message);
      }
    });
  });

  document.querySelectorAll(".close-archives-button").forEach((button) => button.addEventListener("click", closeArchivesModal));
  archivesBackdrop.addEventListener("click", closeArchivesModal);

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (archivesModal.style.display === "flex") {
      closeArchivesModal();
      return;
    }
    closeLogDrawer();
  });
}
