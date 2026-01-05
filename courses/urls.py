from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('login/', views.login, name='login'),
    path('courses/', views.course_list, name='course_list'),
    path('course/<int:course_id>/', views.course_detail, name='course_detail'),
    path('course/<int:course_id>/student/', views.student_course_view, name='student_course_detail'),
    path('course/add/', views.add_course, name='add_course'),
    path('course/<int:course_id>/enroll/', views.enroll_course, name='enroll_course'),
    path('course/<int:course_id>/drop/', views.drop_course, name='drop_course'),
    path('register/teacher/', views.register_teacher, name='register_teacher'),
    path('dashboard/teacher/', views.teacher_dashboard, name='teacher_dashboard'),
    path('course/<int:course_id>/delete/', views.delete_course, name='delete_course'),
    path('course/<int:course_id>/grade/', views.grade_course, name='grade_course'),
    path('register/student/', views.register_student, name='register_student'),
    path('profile/edit/', views.edit_profile, name='edit_profile'),
    path('course/<int:course_id>/comment/', views.add_comment, name='add_comment'),
    path('comment/<int:comment_id>/edit/', views.edit_comment, name='edit_comment'),
    path('comment/<int:comment_id>/delete/', views.delete_comment, name='delete_comment'),
    path('logout/', views.logout, name='logout'),
]