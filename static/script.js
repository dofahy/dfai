const textarea = document.getElementById("input");

textarea.addEventListener("input", () => {
  textarea.style.height = "200px";
  textarea.style.height = Math.max(200, textarea.scrollHeight) + "px";
});

function sendMessage() {
  const userInput = textarea.value;
  const searchQuery = document.getElementById("search_query").value;

  textarea.value = "";
  textarea.removeAttribute("style");

  document.getElementById("search_query").value = "";

  let data = { user_input: userInput };

  if (searchQuery) {
    data.search_query = searchQuery;
  }

  fetch("/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(data),
  })
    .then((response) => response.json())
    .then((data) => {
      if (data.error) {
        document.getElementById("output").textContent = "Error: " + data.error;
      } else {
        document.getElementById("output").textContent = data.response;
        if (data.chat_output) {
          document.querySelector(".chat-output pre").textContent =
            data.chat_output;
        }
      }
      // Scroll to the top of the page
      window.scrollTo({ top: 0, behavior: "smooth" });
    })
    .catch((error) => {
      console.error("Error:", error);
      document.getElementById("output").textContent =
        "Error: Unable to process the request.";
    });
}

// Event listener for the "keypress" event in the textarea
document.getElementById("input").addEventListener("keypress", function (event) {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault(); // Prevent newline in the textarea
    sendMessage(); // Trigger the sendMessage function
  } else if (event.key === "Enter" && event.shiftKey) {
    // Allow Shift+Enter to create a newline at the cursor position
    var textarea = document.getElementById("input");
    var cursorPosition = textarea.selectionStart;
    var textBeforeCursor = textarea.value.substring(0, cursorPosition);
    var textAfterCursor = textarea.value.substring(cursorPosition);
    textarea.value = textBeforeCursor + "\n" + textAfterCursor;
  }
});

// Event listener for the "click" event on the send button
document.getElementById("send_button").addEventListener("click", sendMessage);

document
  .getElementById("clearMemoryButton")
  .addEventListener("click", function () {
    fetch("/clear_memory", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
    })
      .then((response) => response.json())
      .then((data) => {
        alert(data.message);
      })
      .catch((error) => {
        console.error("Error clearing memory:", error);
      });
  });

document.addEventListener("DOMContentLoaded", function () {
  const toggle = document.getElementById("dark-mode-toggle");
  const body = document.body;

  // Check for saved dark mode preference
  if (localStorage.getItem("darkMode") === "enabled") {
    body.classList.add("dark-mode");
    toggle.checked = true;
  }

  toggle.addEventListener("change", function () {
    if (toggle.checked) {
      body.classList.add("dark-mode");
      localStorage.setItem("darkMode", "enabled");
    } else {
      body.classList.remove("dark-mode");
      localStorage.setItem("darkMode", "disabled");
    }
  });
});

// Chat History Modal
const viewLogButton = document.getElementById('view-log-button');
const modal = document.getElementById('log-popup');
const backdrop = document.getElementById('modal-backdrop');
const logContent = document.getElementById('log-content');

function openModal() {
  modal.style.display = 'flex';
  backdrop.style.display = 'block';
  document.body.style.overflow = 'hidden';
}

function closeModal() {
  modal.style.display = 'none';
  backdrop.style.display = 'none';
  document.body.style.overflow = '';
}

document.querySelectorAll('.archive-log-button').forEach(button => {
  button.addEventListener('click', () => {
    fetch('/archive_log', { method: 'POST' })
      .then(response => response.json())
      .then(data => {
        alert(data.message);
        closeModal();
      })
      .catch((error) => {
        console.error("Error archiving log:", error);
      });
  });
});

document.querySelectorAll('.delete-log-button').forEach(button => {
  button.addEventListener('click', () => {
    fetch('/delete_log', { method: 'POST' })
      .then(response => response.json())
      .then(data => {
        alert(data.message);
        closeModal();
      })
      .catch((error) => {
        console.error("Error deleting log:", error);
      });
  });
});

viewLogButton.addEventListener('click', () => {
  fetch('/view_log')
    .then(response => response.text())
    .then(content => {
      logContent.textContent = content;
      openModal();
    });
});

document.querySelectorAll('.close-log-button').forEach(button => {
  button.addEventListener('click', closeModal);
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closeModal();
});
backdrop.addEventListener('click', closeModal); 

// Archive List Modal
const archivesModal = document.getElementById('archives-modal');

const archiveList = document.getElementById('archive-list');

document.querySelectorAll('.archives-log-button').forEach(button => {
  button.addEventListener('click', () => {
    fetch('/list_archives')
      .then(response => response.json())
      .then(files => {
        archiveList.innerHTML = '';

        const fileCountElement = document.getElementById('archive-file-count');
        fileCountElement.textContent = `Select an archive to make it the 
        current log. Total files: ${files.length}`;

        if (files.length === 0) {
          const noItem = document.createElement('li');
          noItem.textContent = "No archives found.";
          archiveList.appendChild(noItem);
        } else {
          files.forEach(file => {
            const item = document.createElement('li');
            item.textContent = file;
            item.style.cursor = "pointer";
            item.addEventListener('click', () => {
              fetch('/unarchive_log', {
                method: 'POST',
                headers: {
                  'Content-Type': 'application/json',
                },
                body: JSON.stringify({ filename: file })
              })
              .then(response => response.json())
              .then(data => {
                alert(data.message);
                closeArchivesModal();
                closeModal();
              });
            });
            archiveList.appendChild(item);
          });
        }

        openArchivesModal();
      })
      .catch(error => {
        console.error("Error fetching archives:", error);
      });
  });
});

const archivesBackdrop = document.getElementById('archives-backdrop');

function openArchivesModal() {
  archivesModal.style.display = 'flex';
  archivesBackdrop.style.display = 'block';
}

function closeArchivesModal() {
  archivesModal.style.display = 'none';
  archivesBackdrop.style.display = 'none';
}

document.querySelectorAll('.close-archives-button').forEach(button => {
  button.addEventListener('click', closeArchivesModal);
});

archivesBackdrop.addEventListener('click', closeArchivesModal); 