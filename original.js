/*
instructions:
 
go into asap, register for classes, choose semester, sort by Computer Science, hit search
 
Change amount of rows displayed from 10 to 50 at the bottom (makes it go 5x faster)
 
go into inspect element, console tab, insert this code
 
*/


clear()
var o = "\n\n\n\n\n";
for (var i = 0; i < sectionResultsCollection.models.length; i++) {
	var a = sectionResultsCollection.models[i].attributes

	if (a.scheduleTypeDescription != 'Lecture')
		continue

	o += ","

	o += a.courseReferenceNumber + ","

	if (a.faculty.length > 0)
		o += '\"' + a.faculty[0].displayName + '\"'
	o += ","


	o += '\"' + a.courseTitle + '\",'

	if (a.meetingsFaculty[0] != null) {
		var m = a.meetingsFaculty[0].meetingTime
		o += m.sunday ? "U" : ""
		o += m.monday ? "M" : ""
		o += m.tuesday ? "T" : ""
		o += m.wednesday ? "W" : ""
		o += m.thursday ? "H" : ""
		o += m.friday ? "F" : ""
		o += m.saturday ? "S" : ""
		o += ","

		var t;
		t = getFormattedMeetingTime(m.beginTime).replaceAll('<span>', '')
		t = t.replaceAll('</span>', '')
		o += t + " - "
		t = getFormattedMeetingTime(m.endTime).replaceAll('<span>', '')
		t = t.replaceAll('</span>', '')
		o += t
	} else {
		o += ","
	}

	o += "," + a.enrollment + ","

	switch (a.courseNumber.charAt(0)) {
		case '1':
			o += "Freshman"
			break;
		case '2':
			o += "Sophomore"
			break;
		case '3':
			o += "Junior"
			break;
		case '4':
			o += "Senior"
			break;
	}


	o += ',,\"' + a.instructionalMethodDescription + "\",,"

	if (a.faculty.length > 0)
		o += a.faculty[0].emailAddress.toLowerCase()
	o += ","

	o += a.subjectDescription + ",,"

	o += "\n"
}
console.log(o)

/*
Create a new file with the extension .csv
 
Right click, open with, Notepad
 
Paste this line at the top:
Students,CRN,Professor,Subject,Days,Times,Enrollment,Level,Priority,Mode,Contact/Speaker,Email,Dept.,Relevant Info,Date
 
Then, go to the next line and paste in the results of the script
 
Rinse and repeat for each page of the asap search
 
To make sure you've done it right, you can export Fall 2023 from notion and see if it looks similar
 
Click the ... at the top right of the page in notion
 
Merge with CSV
 
Select the csv file you created
 
*/
