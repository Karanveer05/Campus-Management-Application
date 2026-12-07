"""All tables, grouped by topic. Import models from here: `from app.models import User`."""
from ._common import utcnow
from .academic import (Event, EventRecipient, Exam, ExamRecipient, ExamResult, LeaveFile, LeaveRequest, LessonPlan,
                       LessonPlanRecipient, Todo)
from .announcement import Announcement, AnnouncementFile, AnnouncementRecipient
from .assignment import Assignment, AssignmentRecipient, AssignmentSubmission
from .chat import (ChatPrefs, ChatRestriction, Conversation, ConversationMember, Message, MessageHidden, PinnedMessage, Poll, PollOption, PollVote, Reaction,
                   StarredMessage, UserBlock)
from .attendance import AttendanceLog, AttendanceRecord
from .org import AppSetting, AuditLog, College, Department, DeptChangeRequest, DeptDocument, StaffCredential, StaffImport, StaffNotice, StaffNoticeFile, StaffNoticeRecipient
from .forms import Form, FormFile, FormQuestion, FormRecipient, FormResponse
from .expenses import (ExpenseUpi, GroupRecurring, ExpenseBudget, ExpenseGroup, ExpenseMember, ExpensePayer, ExpenseShare, GroupActivity, GroupExpense, GroupSettlement, PersonalExpense)
from .fitness import FitnessLog, FitnessProfile, FitnessSlot
from .mentor import MentorGroup, MentorStudent
from .meeting import (Meeting, MeetingMember, MeetingMessage, MeetingNote, MeetingPoll, MeetingPollOption, MeetingPollVote, MeetingQuestion, MeetingQuestionVote,
                      MeetingReaction, MeetingRecording, MeetingShot)
from .notification import Notification
from .otp import OtpCode
from .collegebot import CollegeDoc, CollegeDocPassage
from .selfstudy import Book, BookPassage, PyqPaper, PyqQuestion, QuizAttempt, StudyBlock, StudyExam, StudyRoutine, StudySettings, UserFile
from .curriculum import CurriculumSubject, SyllabusImport, UserSyllabus, UserTeacher
from .timetable import SourceCheck, TimetableEntry, TimetableImport
from .user import LoginFailure, RevokedSession, StudentProfile, TeacherProfile, User

__all__ = ["AppSetting", "AuditLog", "College", "Department", "DeptChangeRequest", "DeptDocument", "StaffCredential", "StaffImport", "StaffNotice", "StaffNoticeFile", "StaffNoticeRecipient", "Form", "FormFile", "FormQuestion", "FormRecipient", "FormResponse", "ExpenseUpi", "GroupRecurring", "ExpenseBudget", "ExpenseGroup", "ExpenseMember", "ExpensePayer", "ExpenseShare", "GroupActivity", "GroupExpense", "GroupSettlement", "PersonalExpense", "FitnessLog", "FitnessProfile", "FitnessSlot", "CollegeDoc", "CollegeDocPassage", "Book", "BookPassage", "PyqPaper", "PyqQuestion", "QuizAttempt", "StudyBlock", "StudyExam", "StudyRoutine", "StudySettings", "UserFile", "UserSyllabus", "UserTeacher","CurriculumSubject", "SyllabusImport", "ChatPrefs", "ChatRestriction", "Conversation", "ConversationMember", "Message", "MessageHidden", "PinnedMessage", "Poll", "PollOption", "PollVote",
           "Reaction", "StarredMessage", "UserBlock", "Event", "EventRecipient", "Exam", "ExamRecipient", "ExamResult", "LeaveFile", "LeaveRequest", "LessonPlan", "LessonPlanRecipient", "Todo", "utcnow", "Announcement", "AnnouncementFile", "AnnouncementRecipient", "Assignment", "AssignmentRecipient", "AssignmentSubmission",
           "AttendanceLog", "AttendanceRecord", "MentorGroup", "MentorStudent", "Notification", "TimetableEntry", "TimetableImport", "SourceCheck", "LoginFailure", "RevokedSession", "StudentProfile", "TeacherProfile", "User", "OtpCode", "Meeting", "MeetingMember", "MeetingMessage", "MeetingNote", "MeetingPoll", "MeetingPollOption", "MeetingPollVote", "MeetingQuestion", "MeetingQuestionVote",
           "MeetingReaction", "MeetingRecording", "MeetingShot"]
