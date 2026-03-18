from datetime import time, timedelta

from src.config import cfg


def time_to_timedelta(t: time) -> timedelta:
    return timedelta(
        hours=t.hour, minutes=t.minute, seconds=t.second,
        microseconds=t.microsecond
    )


def serialize_create_task(task: dict, line_workshop_id: int) -> dict:
    keys_to_remove = ['importance_line_id', 'runtime', 'labour_hours', 'id']
    task['workshop_cooking_id'] = line_workshop_id
    return {k: v for k, v in task.items() if k not in keys_to_remove}


def serialize_update_task(task: dict, line_workshop_id: int) -> dict:
    keys_to_remove = ['importance_line_id', 'runtime', 'labour_hours']
    task['workshop_cooking_id'] = line_workshop_id
    return {k: v for k, v in task.items() if k not in keys_to_remove}


def find_similar_tasks(lines_info: dict, new_task: dict) -> list:
    """Ищет цеха в которых соотв. задачи"""
    line_workshop_ids = []
    for line_workshop_id, line_info in lines_info.items():
        line_tasks = line_info['tasks']
        for line_task in line_tasks:
            if (line_task['product_id'] == new_task['product_id'] and
                    line_task['workshop_recipient_id'] ==
                    new_task['workshop_recipient_id']):
                line_workshop_ids.append(line_workshop_id)
    return line_workshop_ids


def insert_item_in_sorted_list(sorted_list: list, new_item: dict) -> None:
    """Вставляет новый словарь в список, сохраняя сортировку по importance"""
    position = 0
    for i, item in enumerate(sorted_list):

        # Определяем условие для вставки в зависимости от порядка сортировки
        if item['importance'] < new_item['importance']:
            break
        position += 1
    sorted_list.insert(position, new_item)


def insert_new_task(lines_info: dict, new_task: dict) -> None:
    """Вставляет новую задачу в отсортированный список задач"""
    if new_task['count_total'] <= 0:
        return
    new_task['runtime'] = 0
    if new_task['importance_line_id']:
        if new_task['importance_line_id'] in new_task['labour_hours']:
            new_task['runtime'] = (
                new_task['count_total'] /
                new_task['labour_hours'][new_task['importance_line_id']]
            )
        line_info = lines_info.get(new_task['importance_line_id'])
    elif new_task['labour_hours']:
        filtered_items = [
            item for item in lines_info.items()
            if item[0] in new_task['labour_hours']
        ]

        if filtered_items:
            line_workshop_id, line_info = min(
                filtered_items,
                key=lambda line_info: line_info[1]["sum_runtime"]
            )
            new_task['runtime'] = (
                new_task['count_total'] /
                new_task['labour_hours'][line_workshop_id]
            )
        else:
            line_workshop_id, line_info = min(
                lines_info.items(),
                key=lambda line_info: line_info[1]["sum_runtime"]
            )
    else:
        line_workshop_id, line_info = min(
            lines_info.items(),
            key=lambda line_info: line_info[1]["sum_runtime"]
        )
    line_tasks = line_info['tasks']
    insert_item_in_sorted_list(line_tasks, new_task)
    line_info['sum_runtime'] += new_task['runtime']


def merge_new_task(
        lines_info: dict, new_task: dict,
        line_workshop_ids: list, update_task_ids: list,
        delete_task_ids: list
) -> None:
    new_task['count_planned'] = (
        new_task['count_planned'] / len(line_workshop_ids)
    )
    new_task['count_total'] = new_task['count_total'] / len(line_workshop_ids)
    for line_workshop_id in line_workshop_ids:
        line_info = lines_info[line_workshop_id]
        for line_task in line_info['tasks']:
            if (line_task['product_id'] == new_task['product_id'] and
                    line_task['workshop_recipient_id'] ==
                    new_task['workshop_recipient_id']):
                new_count_planned = (
                    line_task['count_planned'] + new_task['count_planned']
                )
                new_count_total = (
                    line_task['count_total'] + new_task['count_total']
                )
                new_task['runtime'] = 0
                if line_workshop_id in new_task['labour_hours']:
                    new_task['runtime'] = (
                        new_task['count_total'] /
                        new_task['labour_hours'][line_workshop_id]
                    )
                new_runtime = (
                    line_task['runtime'] + new_task['runtime']
                )
                if line_task['status'] == cfg.TaskStatuses.PLANNED:
                    if new_count_total <= 0:
                        delete_task_ids.append(line_task['id'])
                    else:
                        line_task['count_planned'] = new_count_planned
                        line_task['count_total'] = new_count_total
                        line_task['runtime'] = new_runtime
                        update_task_ids.append(line_task['id'])
                elif line_task['status'] == cfg.TaskStatuses.WORK:
                    count_completed = (
                        line_task['count_shipped'] +
                        line_task['count_accepted']
                    )
                    workshop_cooking_id = line_task['workshop_cooking_id']
                    runtime_completed = 0
                    if workshop_cooking_id in line_task['labour_hours']:
                        runtime_completed = (
                            count_completed /
                            line_task['labour_hours'][workshop_cooking_id]
                        )
                    if new_count_total > count_completed:
                        line_task['count_planned'] = new_count_planned
                        line_task['count_total'] = new_count_total
                        line_task['runtime'] = new_runtime
                        update_task_ids.append(line_task['id'])
                    elif line_task['count_shipped'] > 0:
                        line_task['count_planned'] = new_count_planned
                        line_task['count_total'] = count_completed
                        line_task['runtime'] = runtime_completed
                        update_task_ids.append(line_task['id'])
                    elif count_completed > 0:
                        line_task['count_planned'] = new_count_planned
                        line_task['count_total'] = count_completed
                        line_task['runtime'] = runtime_completed
                        line_task['status'] = cfg.TaskStatuses.DONE
                        update_task_ids.append(line_task['id'])
                    else:
                        delete_task_ids.append(line_task['id'])
                elif line_task['status'] == cfg.TaskStatuses.DONE:
                    if new_task['count_total'] > 0:
                        line_task['count_planned'] = new_count_planned
                        line_task['count_total'] = new_count_total
                        line_task['runtime'] = new_runtime
                        line_task['status'] = cfg.TaskStatuses.WORK
                        update_task_ids.append(line_task['id'])
                break


def match_tasks(
    cur_plan_tasks: dict,
    delta_order_plan_tasks: dict,
    plan_id: int,
    status: str,
    split_workshops: dict
) -> tuple[list, list, list]:
    create_plan_tasks, update_plan_tasks, delete_plan_task_ids = [], [], []
    for t_key in delta_order_plan_tasks:
        if cur_plan_tasks.get(t_key):
            new_count_total = (
                cur_plan_tasks[t_key]['count_total'] +
                delta_order_plan_tasks[t_key]
            )
            new_count_planned = (
                cur_plan_tasks[t_key]['count_planned'] +
                delta_order_plan_tasks[t_key]
            )
            if cur_plan_tasks[t_key]['status'] == cfg.TaskStatuses.PLANNED:
                if new_count_total <= 0:
                    delete_plan_task_ids.append(
                        cur_plan_tasks[t_key]['id']
                    )
                else:
                    update_plan_tasks.append({
                        "id": cur_plan_tasks[t_key]['id'],
                        "count_total": new_count_total,
                        "status": cur_plan_tasks[t_key]['status'],
                        "count_planned": new_count_planned
                    })
            elif cur_plan_tasks[t_key]['status'] == cfg.TaskStatuses.WORK:
                count_completed = (
                    cur_plan_tasks[t_key]['count_shipped'] +
                    cur_plan_tasks[t_key]['count_accepted']
                )
                if new_count_total > count_completed:
                    update_plan_tasks.append({
                        "id": cur_plan_tasks[t_key]['id'],
                        "count_total": new_count_total,
                        "count_planned": new_count_planned,
                        "status": cur_plan_tasks[t_key]['status'],
                    })
                elif cur_plan_tasks[t_key]['count_shipped'] > 0:
                    update_plan_tasks.append({
                        "id": cur_plan_tasks[t_key]['id'],
                        "count_total": count_completed,
                        "count_planned": new_count_planned,
                        "status": cur_plan_tasks[t_key]['status'],
                    })
                elif count_completed > 0:
                    update_plan_tasks.append({
                        "id": cur_plan_tasks[t_key]['id'],
                        "count_total": count_completed,
                        "count_planned": new_count_planned,
                        "status": cfg.TaskStatuses.DONE,
                    })
                else:
                    delete_plan_task_ids.append(
                        cur_plan_tasks[t_key]['id']
                    )
            elif cur_plan_tasks[t_key]['status'] == cfg.TaskStatuses.DONE:
                if delta_order_plan_tasks[t_key] > 0:
                    update_plan_tasks.append({
                        "id": cur_plan_tasks[t_key]['id'],
                        "count_total": new_count_total,
                        "count_planned": new_count_planned,
                        "status": cfg.TaskStatuses.WORK,
                    })
        else:
            (product_id, workshop_recipient_id, workshop_cooking_id,
             distribution, shipment_date) = t_key
            if (delta_order_plan_tasks[t_key] > 0 or
                    workshop_cooking_id in split_workshops):
                create_plan_tasks.append({
                    "product_id": product_id,
                    "workshop_recipient_id": workshop_recipient_id,
                    "workshop_cooking_id": workshop_cooking_id,
                    "count_total": delta_order_plan_tasks[t_key],
                    "count_planned": delta_order_plan_tasks[t_key],
                    "count_shipped": 0,
                    "count_accepted": 0,
                    "plan_id": plan_id,
                    "status": status,
                    "distribution": distribution,
                    "shipment_date": shipment_date
                })

    return create_plan_tasks, update_plan_tasks, delete_plan_task_ids
