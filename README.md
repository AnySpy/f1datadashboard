# f1datadashboard
Project utilizing the fast f1 api to make f1 data telemetry easier to read and digest.

## Installs Needed for Project
The installs you will need are within the requirements.txt file to download the files use command

`pip3 install -r requirements.txt`
or 
`pip install -r requirements.txt`
depending on your pip setup

## Session cache

The local `f1_data.db` keeps up to 10 sessions. When another session is loaded,
the least-recently-used session and its associated data are deleted. Session
IDs are reused as cache slots from 1 to 10. Selecting a cached session updates
its last-used time, stored as a readable UTC timestamp across application restarts.

