"""
Author: Donal Fahy
Contributing:
"""

import requests
from bs4 import BeautifulSoup


class WebScraper:

    def fetch_content_from_url(self, url):
        """
        Used to fetch and extract content from a given URL.
        """
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }
        try:
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()
        except requests.exceptions.Timeout:
            return "The request timed out."
        except requests.RequestException as e:
            return f"Failed to retrieve the URL. Error: {e}"

        soup = BeautifulSoup(response.text, "html.parser")

        # TO DO - allow user to select what data to scrape on the frontend.

        # pre_tags = soup.find_all("pre")
        # pre_texts = [pre.get_text() for pre in pre_tags]

        # unordered_lists = soup.find_all("ul")
        # ul_texts = []
        # for ul in unordered_lists:
        #     li_texts = [li.get_text() for li in ul.find_all("li")]
        #     ul_texts.append("\n".join(li_texts))

        if "wikipedia.org" in url:
            tables = soup.find_all("table", class_="infobox")
            table_texts = []
            for table in tables:
                rows = table.find_all("tr")
                for row in rows:
                    cells = row.find_all(["th", "td"])
                    row_data = []
                    for cell in cells:
                        colspan = int(cell.get("colspan", 1))
                        cell_texts = [cell.text] * colspan
                        row_data.extend(cell_texts)

                    table_texts.append("\n".join(row_data))
            content = "\n\n".join(table_texts)
            return content
        else:
            paragraphs = soup.find_all("p")
            paragraph_texts = [p.get_text() for p in paragraphs]
            content = "\n\n".join(paragraph_texts)
            return content
