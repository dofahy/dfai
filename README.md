# DFAI - AI Chatbot

A chatbot interface written in Python using the Flask framework.
It connects to Oracle Cloud Infrastructure (OCI) and uses Large Language Models (LLMs) hosted on the cloud service.
The app can run on Windows, Linux or Mac.
It can scrape web pages to improve the response of the LLM.

## Features

- **LLM Response**: It sends data to an LLM and parses the response.
- **Chat Memory**: It stores conversation history and formats it for subsequent prompts.
- **Web Page Scraping**: It can scrape pages from a given URL.
- **Archive Chats**: The logs of chats can be archived, restored or deleted.

![DFAI Screenshot](dfai.jpg)
*DFAI (Dark Theme)*

## How it Works

1. The user inputs a message and it is sent to the OCI AI service which hosts LLM models.
2. If a URL is provided, that data will be sent too.
3. The AI service returns the LLM's response.

## Running the Project

To run the project after setup, simply execute the following command:
 - python app.py

If running the app for the first time, carry out the following steps:
 - Install python3 version 3.10+ and git.
    - https://www.python.org/downloads/
    - https://gitforwindows.org/
 - Clone the repo.
    - git clone git@github.com:dofahy/dfai.git
 - In the app directory, create a virtual environment.
    - python -m venv .venv
 - Activate the environment and install the dependencies.
    - source .venv/bin/activate
    - pip install -r requirements.txt
    - or pip install --proxy http://proxy-server:port -r requirements.txt

To use the OCI AI Service perform the following:
 - Sign up for OCI free tier.
  - https://www.oracle.com/cloud/free/
 - Generate an oci_key.pem pair in the app folder.
    ```
    openssl genrsa -out oci_key.pem 2048
    openssl rsa -pubout -in oci_key.pem -out oci_key_pub.pem
    Or
    ssh-keygen -t rsa -b 2048 -m PEM -f oci_key.pem
    ssh-keygen -f oci_key.pem -e -m PEM > oci_key_pub.pem
    ```
    - Upload oci_key_pub.pem to your OCI user’s API Keys.

Create a config file, for example dfai.conf, using your tenancy information:
```
[DEFAULT]
user=
fingerprint=
tenancy=
region=
key_file=oci_key.pem
```

Create a .env file using the env_template.txt file and your tenancy information.

More information about OCI configuration can be found at:
https://docs.oracle.com/en-us/iaas/Content/API/Concepts/sdkconfig.htm
.venv/lib/python3.10/site-packages/oci/config.py

## Contributing

If you'd like to contribute to this project, please fork the repository and submit a pull request.
You can also report any issues or suggest new features by creating an issue in the repository.

## License

This project is licensed under the Apache 2 License. See the LICENSE file for more information.
