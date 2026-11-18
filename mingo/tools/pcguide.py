"""What is left of the team's list of PC problems («Problemi del PC e soluzioni»): its guides are all in the problem
packages now (mingo/packages/*/__init__.py, PROBLEMS); the file guides (long_path, wrong_app, file_in_use, archive,
recycle_bin) are in the files package."""

# problems that the older checks answer better: the certificate is the PC's date, the DNS error is internet (both are
# in the internet package now, with same_as: kept here so fixit.PROBLEMS leaves them out)
SAME_AS = {"cert_error": "time", "dns_error": "internet"}
