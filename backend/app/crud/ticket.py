from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..model.ticket import Ticket, TicketRecord


def list_tickets(session: Session, client_id: str | None, status: str | None) -> list[Ticket]:
    statement = select(Ticket)
    if client_id is not None:
        statement = statement.where(Ticket.client_id == client_id)
    if status is not None:
        statement = statement.where(Ticket.status == status)
    return list(session.scalars(statement.order_by(Ticket.id.desc())))


def get_ticket(session: Session, client_id: str | None, ticket_id: int) -> Ticket | None:
    statement = select(Ticket).where(Ticket.id == ticket_id)
    if client_id is not None:
        statement = statement.where(Ticket.client_id == client_id)
    return session.scalar(statement)


def insert_ticket_if_new(
    session: Session, client_id: str, request_id: str, content_hash: str,
    title: str, description: str,
) -> int | None:
    # 首先获取 SQLite 写锁，避免并发重试同时创建两张工单。
    return session.scalar(
        insert(Ticket)
        .values(
            client_id=client_id, request_id=request_id, content_hash=content_hash,
            title=title, description=description, status="pending", version=1,
            conversation_snapshot=[],
        )
        .on_conflict_do_nothing(index_elements=[Ticket.client_id, Ticket.request_id])
        .returning(Ticket.id)
    )


def find_request(session: Session, client_id: str, request_id: str) -> Ticket:
    return session.scalars(
        select(Ticket).where(Ticket.client_id == client_id, Ticket.request_id == request_id)
    ).one()


def update_status(
    session: Session, client_id: str | None, ticket_id: int, previous_status: str,
    status: str, version: int, resolution: str = "",
) -> int | None:
    statement = update(Ticket).where(
        Ticket.id == ticket_id, Ticket.status == previous_status, Ticket.version == version,
    )
    if client_id is not None:
        statement = statement.where(Ticket.client_id == client_id)
    return session.scalar(
        statement
        .values(status=status, version=version + 1, resolution=resolution)
        .returning(Ticket.id)
    )


def find_record(session: Session, ticket_id: int, actor_id: str, request_id: str) -> TicketRecord | None:
    return session.scalar(select(TicketRecord).where(
        TicketRecord.ticket_id == ticket_id, TicketRecord.actor_id == actor_id,
        TicketRecord.request_id == request_id,
    ))


def add_record(
    session: Session, ticket_id: int, actor_id: str, actor_name: str,
    request_id: str, action: str, content: str, status: str, ticket_version: int,
) -> None:
    session.add(TicketRecord(
        ticket_id=ticket_id, actor_id=actor_id, actor_name=actor_name,
        request_id=request_id, action=action, content=content, status=status,
        ticket_version=ticket_version,
    ))
