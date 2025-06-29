# DFAI - AI Chatbot

A chatbot interface written in Python using the Flask framework.
It connects to Oracle Cloud Infrastructure (OCI) and uses Large Language Models (LLMs) hosted on the cloud service.
It can scrape web pages to improve the response of the LLM.

## Features

-   **LLM Response**: It sends data to an LLM and parses the response.
-   **Chat Memory**: It stores conversation history and formats it for subsequent prompts.
-   **Web Page Scraping**: It can scrape pages from a given URL.
-   **Archive Chats**: The logs of chats can be archived, restored or deleted.

## How it Works

1. The user inputs a message and it is sent to the OCI AI service which hosts LLM models.
3. If a URL is provided, that data will be sent too.
4. The AI service returns the LLM's response.

## Running the Project

To run the project after setup, simply execute the following command:
python dfai.py

If running the app for the first time, carry out the following steps:
Clone the repo.
In the app directory, create a virtual environment.
python -m venv .venv
Activate the environment and install the dependencies.
pip install -r requirements.txt

To use the OCI AI Service perform the following:
Sign up for OCI free tier.
Generate a personal_OCI_key.pem using the web OCI console.
Create a config file, for example dfai.conf, that contains:

[DEFAULT]
user=
fingerprint=
tenancy=
region=
key_file=personal_OCI_key.pem

Fill in the above values using your free tier tenancy information.

Create a .env file using the env_template.txt file.
Again, fill it in with tenancy information.

More information about OCI configuration can be found at:
https://docs.oracle.com/en-us/iaas/Content/API/Concepts/sdkconfig.htm
and by checking the code in the oci package like
.venv/lib/python3.10/site-packages/oci/config.py


## Contributing

If you'd like to contribute to this project, please fork the repository and submit a pull request.
You can also report any issues or suggest new features by creating an issue in the repository.

## License

This project is licensed under the Apache 2 License. See the LICENSE file for more information.
