"""Arbeitnow Decathlon internship listings from real-world validation (Search C).

Two URLs, same title, overlapping but not identical HTML descriptions.
"""

DECATHLON_INTERNSHIP_URL_A = (
    "https://www.arbeitnow.fr/jobs/companies/decathlontechnology/"
    "data-scientist-internship-downstream-forecast-lille-upline-nord-paris-paris-309919"
)
DECATHLON_INTERNSHIP_URL_B = (
    "https://www.arbeitnow.fr/jobs/companies/junior-data-scientist-downstream-demand-forecast-value-chain/"
    "data-scientist-internship-downstream-forecast-lille-upline-nord-paris-paris-266426"
)

_SHARED_BODY = (
    "<p>As part of the Data Supply Chain ecosystem, the Downstream Demand Forecast team "
    "designs cutting-edge Machine Learning solutions for multi-echelon demand forecasting. "
    "You will join Data Scientists, Data Analysts, and ML Engineers in Lille and Paris. "
    "Topics include probabilistic forecasting, hierarchical reconciliation, and omnichannel "
    "supply chain engines. Python, Spark, Tensorflow, Pytorch, and Pyspark are used daily.</p>"
    * 8
)

# Listing A: French conclusion. Listing B: Agentic AI bullet and English conclusion.
DECATHLON_DESCRIPTION_A = f"""<h3><strong>Decathlon Digital</strong></h3>
{_SHARED_BODY}
<ul>
<li>Stay updated on industry trends in data science and supply chain management.</li>
</ul>
<div class="content-conclusion"><p><strong>DECATHLON DIGITAL </strong></p>
<p>Imaginez si la technologie nous permettait de repousser les frontières.</p></div>"""

DECATHLON_DESCRIPTION_B = f"""<h3><strong>Decathlon Digital</strong></h3>
{_SHARED_BODY}
<ul>
<li>Stay updated on trends in data science, Agentic AI and supply chain management.</li>
</ul>
<div class="content-conclusion"><p><strong>DECATHLON DIGITAL CONTEXT </strong></p>
<p>What if technology allowed us to push boundaries in sports?</p></div>"""

DECATHLON_TITLE = "Data Scientist - Internship - Downstream Forecast (f/m/d)"
DECATHLON_LOCATION = "Lille, Upline, Nord; Paris, Paris"