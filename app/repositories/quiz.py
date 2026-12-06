from app.models.quiz import Quiz, QuizSubmission
from app.repositories.base import BaseRepository


class QuizRepository(BaseRepository[Quiz]):
    model = Quiz


class QuizSubmissionRepository(BaseRepository[QuizSubmission]):
    model = QuizSubmission
