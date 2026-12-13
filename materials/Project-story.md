## Inspiration

A crash happens at an intersection. A law firm needs to know which door to knock on before a camera owner overwrites the recording. A business directory gets you part of the way. It misses the camera above the side entrance, the apartment across the street and the building with no shopfront.

Swans brought us that gap. We built SightLine around one question. Given a pin on a map, where should the team ask for footage first?

## What we built

Paste a US latitude and longitude. SightLine produces two separate lists.

* **Nearby businesses** with names, postal addresses, phone numbers and websites or email addresses where available. Incomplete entries are flagged.
* **Premises with a visible camera** with a postal address, the source photograph and a close-up. A reviewer must confirm the fixture and check the address before it enters the printable report.

The distinction matters. The closest shop might occupy the wrong building. A camera visible in an old photograph might no longer be there. The report gives the reviewer a lead to pursue and a way to check it.

## How it works

A Python service searches for nearby businesses and address records while it collects credited street photographs from KartaView and Wikimedia Commons. OWLv2 runs locally through ONNX Runtime and proposes areas to inspect. A second pass examines smaller regions where distant cameras can disappear when a whole photograph is resized.

Reviewers can compare the crop with the full image, reject a false alarm or draw a box around a missed camera. They can also inspect which directions have no useful photographs. Street View and 3D maps provide location context separately. The workflow stops before anyone contacts a property owner.

## What we tested and learned

We ran the five practice locations supplied by Swans. In an initial pass, 75 of 104 business listings had all requested fields. Completeness still leaves the branch and contact details to check.

In a separate detailed review, our team rejected all 19 model suggestions. Reviewers found two cameras manually and checked both premises addresses. Two locations in that run had no usable street photography. We kept those gaps visible.

That result changed our priorities. A reviewer needs to find what the model missed just as easily as they can dismiss a bad suggestion. We added manual marking, crop refinement and a way to inspect the source behind each finding.

## What comes next

We want to compare SightLine with a manual search on new locations, measuring time to the first correctly addressed camera lead, missed cameras and false alarms. A visible camera alone cannot tell us whether it recorded a particular crash or whether footage still exists.
